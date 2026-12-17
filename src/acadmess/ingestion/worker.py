"""Bounded background worker executing queued document IngestionJob tasks."""

import logging
import tempfile
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.config import Settings
from acadmess.db.models import Document, IngestionJob
from acadmess.ingestion.pipeline import IngestionService
from acadmess.services.workspaces import WorkspaceService
from acadmess.storage.base import StorageBackend

logger = logging.getLogger(__name__)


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
    embed: bool = True
    force: bool = True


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

    def _run_task(self, task: QueuedIngestionTask) -> None:
        try:
            source_bytes = self.storage.read_bytes(task.source_storage_key)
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
                staged = Path(tmp_dir) / task.source_filename
                staged.write_bytes(source_bytes)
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
                        render_pages=task.render_pages,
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
                    job = session.scalar(
                        select(IngestionJob).where(IngestionJob.id == task.job_id)
                    )
                    doc = session.scalar(
                        select(Document).where(Document.id == task.document_id)
                    )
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

    def shutdown(self, wait: bool = True) -> None:
        if self._executor is not None:
            self._executor.shutdown(wait=wait, cancel_futures=False)
            self._executor = None
