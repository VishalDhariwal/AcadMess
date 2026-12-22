"""Bounded background worker executing queued document IngestionJob tasks."""

import logging
import tempfile
import time
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.config import Settings
from acadmess.db.models import Document, IngestionJob
from acadmess.ingestion.pipeline import IngestionService
from acadmess.services.workspaces import WorkspaceService
from acadmess.storage.base import StorageBackend

logger = logging.getLogger(__name__)
_STALE_RUNNING_JOB_AFTER = timedelta(minutes=10)


@dataclass(frozen=True)
class QueuedIngestionTask:
    """Parameters needed by a worker thread to execute an already-queued IngestionJob."""

    job_id: uuid.UUID
    document_id: uuid.UUID
    subject_code: str
    university: str | None
    unit_order: int | None
    doc_type: str
    doc_order: int
    title: str | None
    is_published: bool
    parent_document_id: uuid.UUID | None
    source_storage_key: str
    source_filename: str
    workspace_id: uuid.UUID | None = None
    uploaded_by_user_id: uuid.UUID | None = None
    render_pages: bool = True
    parse_images: bool = True
    deep_extraction: bool = False
    include_outputs: bool = True
    embed: bool = True
    force: bool = True
    quota_reserved: bool = False

    def as_payload(self) -> dict[str, object]:
        """Serialize task parameters for an external worker process."""
        return {
            "job_id": str(self.job_id),
            "document_id": str(self.document_id),
            "subject_code": self.subject_code,
            "university": self.university,
            "unit_order": self.unit_order,
            "doc_type": self.doc_type,
            "doc_order": self.doc_order,
            "title": self.title,
            "is_published": self.is_published,
            "parent_document_id": str(self.parent_document_id) if self.parent_document_id else None,
            "source_storage_key": self.source_storage_key,
            "source_filename": self.source_filename,
            "workspace_id": str(self.workspace_id) if self.workspace_id else None,
            "uploaded_by_user_id": (
                str(self.uploaded_by_user_id) if self.uploaded_by_user_id else None
            ),
            "render_pages": self.render_pages,
            "parse_images": self.parse_images,
            "deep_extraction": self.deep_extraction,
            "include_outputs": self.include_outputs,
            "embed": self.embed,
            "force": self.force,
            "quota_reserved": self.quota_reserved,
        }

    @classmethod
    def from_payload(cls, value: dict[str, object]) -> "QueuedIngestionTask":
        return cls(
            job_id=uuid.UUID(str(value["job_id"])),
            document_id=uuid.UUID(str(value["document_id"])),
            subject_code=str(value["subject_code"]),
            university=str(value["university"]) if value.get("university") is not None else None,
            unit_order=int(value["unit_order"]) if value.get("unit_order") is not None else None,
            doc_type=str(value["doc_type"]),
            doc_order=int(value["doc_order"]),
            title=str(value["title"]) if value.get("title") is not None else None,
            is_published=bool(value["is_published"]),
            parent_document_id=(
                uuid.UUID(str(value["parent_document_id"]))
                if value.get("parent_document_id")
                else None
            ),
            source_storage_key=str(value["source_storage_key"]),
            source_filename=str(value["source_filename"]),
            workspace_id=(
                uuid.UUID(str(value["workspace_id"])) if value.get("workspace_id") else None
            ),
            uploaded_by_user_id=(
                uuid.UUID(str(value["uploaded_by_user_id"]))
                if value.get("uploaded_by_user_id")
                else None
            ),
            render_pages=bool(value.get("render_pages", True)),
            parse_images=bool(value.get("parse_images", True)),
            deep_extraction=bool(value.get("deep_extraction", False)),
            include_outputs=bool(value.get("include_outputs", True)),
            embed=bool(value.get("embed", True)),
            force=bool(value.get("force", True)),
            quota_reserved=bool(value.get("quota_reserved", False)),
        )


class IngestionWorker:
    """Bounded ThreadPoolExecutor worker preventing concurrent Mac RAM spikes & tunnel timeouts."""

    def __init__(
        self,
        *,
        session_provider: Callable[[], AbstractContextManager[Session]],
        storage: StorageBackend,
        ingestion_service_factory: Callable[[bool], IngestionService],
        settings: Settings,
        workspace_service: WorkspaceService | None = None,
    ) -> None:
        self.session_provider = session_provider
        self.storage = storage
        self.ingestion_service_factory = ingestion_service_factory
        self.settings = settings
        self.workspace_service = workspace_service or WorkspaceService()
        self._max_workers = max(1, settings.ingestion_workers)
        self._executor: ThreadPoolExecutor | None = None

    def _get_executor(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=self._max_workers,
                thread_name_prefix="acadmess-ingest",
            )
        return self._executor

    def submit(self, task: QueuedIngestionTask) -> Future[None]:
        """Enqueue ``task`` onto the bounded background pool."""
        return self._get_executor().submit(self._run_task, task)

    def process_next_queued(self) -> bool:
        """Claim and process one persisted task; safe for multiple PostgreSQL workers."""
        task: QueuedIngestionTask | None = None
        with self.session_provider() as session:
            self._requeue_stale_running_jobs(session)
            job = session.scalar(
                select(IngestionJob)
                .where(IngestionJob.status == "queued")
                .order_by(IngestionJob.created_at.asc())
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if job is None:
                return False
            payload = (job.stats_json or {}).get("queued_task")
            if not isinstance(payload, dict):
                job.status = "failed"
                job.stage = "failed"
                job.error_message = "Queued ingestion task payload is missing."
                job.finished_at = datetime.now(UTC)
                doc = session.scalar(select(Document).where(Document.id == job.document_id))
                if doc is not None:
                    doc.ingestion_status = "failed"
                    doc.is_published = False
                return True
            try:
                task = QueuedIngestionTask.from_payload(payload)
            except (KeyError, TypeError, ValueError) as exc:
                job.status = "failed"
                job.stage = "failed"
                job.error_message = "Queued ingestion task payload is invalid."
                job.finished_at = datetime.now(UTC)
                doc = session.scalar(select(Document).where(Document.id == job.document_id))
                if doc is not None:
                    doc.ingestion_status = "failed"
                    doc.is_published = False
                logger.error(
                    "Invalid queued ingestion task: job=%s error=%s",
                    job.id,
                    type(exc).__name__,
                )
                return True
            job.status = "running"
            job.stage = "queued"
            job.started_at = datetime.now(UTC)
        self._run_task(task)
        return True

    @staticmethod
    def _requeue_stale_running_jobs(session: Session) -> None:
        """Requeue old running jobs left behind by a stopped worker process."""
        cutoff = datetime.now(UTC) - _STALE_RUNNING_JOB_AFTER
        stale_jobs = session.scalars(
            select(IngestionJob)
            .where(
                IngestionJob.status == "running",
                IngestionJob.started_at.is_not(None),
                IngestionJob.started_at < cutoff,
            )
            .order_by(IngestionJob.started_at.asc())
            .with_for_update(skip_locked=True)
            .limit(100)
        ).all()
        for job in stale_jobs:
            # Keep queued_task and other job metadata; only clear run-specific state.
            stats = dict(job.stats_json or {})
            stats.pop("worker_heartbeat_at", None)
            job.stats_json = stats
            job.status = "queued"
            job.stage = "queued"
            job.started_at = None
            job.finished_at = None
            job.error_message = None

            doc = session.get(Document, job.document_id)
            if doc is not None and doc.ingestion_status == "processing":
                doc.ingestion_status = "pending"

            logger.warning("Requeued stale ingestion job after worker interruption: %s", job.id)

    def run_forever(self, *, poll_interval_seconds: float = 2.0) -> None:
        """Poll PostgreSQL and process queued documents outside the public web process."""
        import threading

        interval = max(0.1, poll_interval_seconds)
        if self._max_workers <= 1:
            try:
                while True:
                    if not self.process_next_queued():
                        time.sleep(interval)
            except KeyboardInterrupt:
                logger.info("Ingestion worker stopping after interrupt.")
            return

        stop_event = threading.Event()

        def _worker_loop() -> None:
            while not stop_event.is_set():
                try:
                    if not self.process_next_queued():
                        stop_event.wait(interval)
                except Exception:
                    logger.exception("Ingestion worker loop error; retrying.")
                    stop_event.wait(interval)

        threads = [
            threading.Thread(
                target=_worker_loop,
                name=f"acadmess-ext-ingest-{idx}",
                daemon=True,
            )
            for idx in range(self._max_workers)
        ]
        for thread in threads:
            thread.start()
        try:
            while any(thread.is_alive() for thread in threads):
                time.sleep(0.5)
        except KeyboardInterrupt:
            logger.info("Ingestion worker stopping after interrupt.")
            stop_event.set()
            for thread in threads:
                thread.join(timeout=5.0)

    def _run_task(self, task: QueuedIngestionTask) -> None:
        try:
            service = self.ingestion_service_factory(task.embed)

            with self.session_provider() as session:
                job = session.scalar(select(IngestionJob).where(IngestionJob.id == task.job_id))
                doc = session.scalar(select(Document).where(Document.id == task.document_id))
                if job is not None:
                    job.status = "running"
                    job.stage = "parsing"
                    job.started_at = datetime.now(UTC)
                if doc is not None:
                    doc.ingestion_status = "processing"
                session.flush()

            with tempfile.TemporaryDirectory(prefix="acadmess_worker_") as tmp_dir:
                suffix = Path(task.source_filename).suffix.lower()
                staged = Path(tmp_dir) / f"source{suffix}"
                self.storage.copy_to_path(task.source_storage_key, staged)
                with self.session_provider() as session:
                    result = service.ingest_file(
                        session,
                        staged,
                        subject_code=task.subject_code,
                        university=task.university,
                        workspace_id=task.workspace_id,
                        unit_order=task.unit_order,
                        doc_type=task.doc_type,
                        doc_order=task.doc_order,
                        title=task.title,
                        is_published=task.is_published,
                        uploaded_by_user_id=task.uploaded_by_user_id,
                        parent_document_id=task.parent_document_id,
                        existing_document_id=task.document_id,
                        existing_job_id=task.job_id,
                        source_filename=task.source_filename,
                        render_pages=task.render_pages and task.parse_images,
                        parse_images=task.parse_images,
                        deep_extraction=task.deep_extraction,
                        include_outputs=task.include_outputs,
                        embed=task.embed,
                        force=task.force,
                    )
                    doc = session.scalar(select(Document).where(Document.id == task.document_id))
                    if doc is not None and getattr(doc, "workspace_id", None) is not None:
                        self.workspace_service.check_page_quota(
                            session,
                            doc.workspace_id,
                            added_pages=0,
                        )
                    logger.info(
                        "Background ingestion completed: job=%s doc=%s pages=%d",
                        task.job_id,
                        result.document_id,
                        result.total_pages,
                    )
        except Exception as exc:
            logger.exception("Background ingestion failed: job=%s", task.job_id)
            try:
                with self.session_provider() as session:
                    job = session.scalar(select(IngestionJob).where(IngestionJob.id == task.job_id))
                    doc = session.scalar(select(Document).where(Document.id == task.document_id))
                    if doc is not None:
                        doc.ingestion_status = "failed"
                        doc.is_published = False
                    if job is not None:
                        job.status = "failed"
                        job.stage = "failed"
                        job.error_message = str(exc)
                        job.finished_at = datetime.now(UTC)
                    session.flush()
            except Exception:
                logger.exception("Failed recording job failure for job=%s", task.job_id)
        finally:
            if task.quota_reserved and task.workspace_id is not None:
                try:
                    with self.session_provider() as session:
                        doc = session.scalar(
                            select(Document).where(Document.id == task.document_id)
                        )
                        self.workspace_service.release_upload_reservation(
                            session,
                            task.workspace_id,
                            reserved_bytes=int(doc.file_size_bytes or 0) if doc else 0,
                        )
                except Exception:
                    logger.exception(
                        "Failed releasing upload quota reservation for job=%s", task.job_id
                    )

    def shutdown(self, wait: bool = True) -> None:
        if self._executor is not None:
            self._executor.shutdown(wait=wait, cancel_futures=False)
            self._executor = None
