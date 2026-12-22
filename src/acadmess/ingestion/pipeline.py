"""End-to-end document ingestion orchestrator."""

import hashlib
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.db.models import (
    Chunk,
    Document,
    IngestionJob,
    Page,
    StructuredTable,
    VisualAsset,
)
from acadmess.ingestion.chunker import chunk_page
from acadmess.ingestion.formatting import strip_nul_bytes
from acadmess.ingestion.image_parser import IMAGE_EXTENSIONS, ImageParser
from acadmess.ingestion.ipynb_parser import IpynbParser
from acadmess.ingestion.models import ExtractedDocument
from acadmess.ingestion.vision_enricher import VisionEnricher
from acadmess.providers.vision import NoOpVisionProvider, VisionProvider
from acadmess.retrieval.indexer import EmbeddingIndexer
from acadmess.services.courses import CourseService
from acadmess.storage.base import (
    StorageBackend,
    asset_image_key,
    document_source_key,
    page_image_key,
)


class FileParser(Protocol):
    """Common interface for format-specific parsers."""

    def parse(
        self,
        file_path: Path,
        *,
        title: str | None = None,
        render_slides: bool = True,
        strict_render: bool = False,
    ) -> ExtractedDocument: ...


class IngestionResult(BaseModel):
    """Summary returned after ingesting a single document."""

    document_id: uuid.UUID
    job_id: uuid.UUID | None = None
    subject_code: str
    title: str
    skipped: bool = False
    total_pages: int
    total_chunks: int
    total_tables: int
    total_assets: int
    version_group_id: uuid.UUID | None = None
    version_number: int = 1
    is_published: bool = True
    render_warning: str | None = None


def sha256_file(file_path: Path) -> str:
    """Compute SHA-256 hex digest for deduplication."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


class IngestionService:
    """Coordinates deduplication, extraction, asset persistence, and chunking."""

    INGESTION_VERSION = "v1"

    def __init__(
        self,
        storage: StorageBackend,
        *,
        pptx_parser: object,
        pdf_parser: object,
        docx_parser: object,
        ipynb_parser: object | None = None,
        image_parser: object | None = None,
        vision_provider: VisionProvider | None = None,
        vision_enricher: VisionEnricher | None = None,
        embedding_indexer: EmbeddingIndexer | None = None,
        course_service: CourseService | None = None,
        progress_session_provider: Callable[[], AbstractContextManager[Session]] | None = None,
    ) -> None:
        self.storage = storage
        self.pptx_parser = pptx_parser
        self.pdf_parser = pdf_parser
        self.docx_parser = docx_parser
        self.ipynb_parser = ipynb_parser or IpynbParser()
        self.image_parser = image_parser or ImageParser()
        self.vision_provider = vision_provider or NoOpVisionProvider()
        self.vision_enricher = vision_enricher or VisionEnricher(self.vision_provider)
        self.embedding_indexer = embedding_indexer
        self.course_service = course_service or CourseService()
        self.progress_session_provider = progress_session_provider

    def _commit_job_stage(self, session: Session, job: IngestionJob, stage: str) -> None:
        """Commit a visible job stage independently of the document transaction."""
        if self.progress_session_provider is None or job in session.new:
            job.status = "completed" if stage == "done" else "running"
            job.stage = stage
            if stage == "done":
                job.finished_at = datetime.now(UTC)
            elif job.started_at is None:
                job.started_at = datetime.now(UTC)
            session.flush()
            return

        with self.progress_session_provider() as progress_session:
            current_job = progress_session.get(IngestionJob, job.id)
            if current_job is None:
                return
            current_job.status = "completed" if stage == "done" else "running"
            current_job.stage = stage
            if stage == "done":
                current_job.finished_at = datetime.now(UTC)
            elif current_job.started_at is None:
                current_job.started_at = datetime.now(UTC)

    def ingest_file(
        self,
        session: Session,
        file_path: Path,
        *,
        subject_code: str,
        university: str | None = None,
        workspace_id: uuid.UUID | None = None,
        unit_order: int | None = None,
        doc_type: str = "slides",
        doc_order: int = 0,
        title: str | None = None,
        is_published: bool = True,
        uploaded_by_user_id: uuid.UUID | None = None,
        parent_document_id: uuid.UUID | None = None,
        existing_document_id: uuid.UUID | None = None,
        existing_job_id: uuid.UUID | None = None,
        source_filename: str | None = None,
        render_pages: bool = True,
        strict_render: bool = False,
        parse_images: bool = True,
        deep_extraction: bool = False,
        include_outputs: bool = True,
        embed: bool = True,
        force: bool = False,
    ) -> IngestionResult:
        if not file_path.is_file():
            raise FileNotFoundError(f"Input file not found: {file_path}")

        ext = file_path.suffix.lower()
        allowed = {".pdf", ".pptx", ".docx", ".ipynb"} | IMAGE_EXTENSIONS
        if ext not in allowed:
            raise ValueError(
                f"Unsupported file extension {ext!r}; "
                "expected .pdf, .pptx, .docx, .ipynb, or an image (.png/.jpg/.jpeg/.webp)."
            )

        parent_doc: Document | None = None
        if parent_document_id is not None:
            parent_doc = session.scalar(
                select(Document).where(Document.id == parent_document_id)
            )
            if parent_doc is None:
                raise ValueError(f"Parent document {parent_document_id} not found.")
            subject = parent_doc.subject
        else:
            subject = self.course_service.get_subject_by_code(
                session,
                subject_code,
                university=None if workspace_id is not None else university,
                workspace_id=workspace_id,
            )
            if subject is None:
                raise ValueError(
                    f"Subject {subject_code!r} not found. "
                    "Create it first with `acadmess subject create`."
                )

        unit = None
        if unit_order is not None:
            unit = self.course_service.get_unit_by_order(
                session, subject_id=subject.id, unit_order=unit_order
            )
            if unit is None:
                raise ValueError(
                    f"Unit order {unit_order} not found for subject {subject.code}."
                )

        file_hash = sha256_file(file_path)
        version_group_id: uuid.UUID | None = None
        version_number = 1
        previous_version_id: uuid.UUID | None = None
        effective_published = is_published

        if existing_document_id is not None:
            existing_doc = session.scalar(
                select(Document).where(Document.id == existing_document_id)
            )
            if existing_doc is None:
                raise ValueError(f"Queued document {existing_document_id} not found.")
            version_group_id = existing_doc.version_group_id or existing_doc.id
            version_number = getattr(existing_doc, "version_number", 1) or 1
            previous_version_id = getattr(existing_doc, "previous_version_id", None)
            effective_published = existing_doc.is_published
        elif parent_doc is not None:
            version_group_id = parent_doc.version_group_id or parent_doc.id
            if parent_doc.version_group_id is None:
                parent_doc.version_group_id = version_group_id
                session.flush()

            versions = list(
                session.scalars(
                    select(Document)
                    .where(Document.version_group_id == version_group_id)
                    .order_by(Document.version_number.desc())
                ).all()
            )
            existing_doc = next(
                (v for v in versions if v.file_sha256 == file_hash),
                None,
            )
            if (
                existing_doc is not None
                and not force
                and existing_doc.ingestion_status == "ready"
                and existing_doc.ingestion_version == self.INGESTION_VERSION
            ):
                return IngestionResult(
                    document_id=existing_doc.id,
                    subject_code=subject.code,
                    title=existing_doc.title,
                    skipped=True,
                    total_pages=existing_doc.total_pages,
                    total_chunks=sum(len(p.chunks) for p in existing_doc.pages),
                    total_tables=sum(len(p.tables) for p in existing_doc.pages),
                    total_assets=sum(len(p.visual_assets) for p in existing_doc.pages),
                    version_group_id=existing_doc.version_group_id,
                    version_number=existing_doc.version_number,
                    is_published=existing_doc.is_published,
                )

            latest = versions[0] if versions else parent_doc
            version_number = (latest.version_number if latest else 1) + 1
            previous_version_id = latest.id if latest else parent_doc.id
            # New versions always start as Draft so published student materials stay intact.
            effective_published = False
            existing_doc = None
        else:
            existing_doc = session.scalar(
                select(Document).where(
                    Document.subject_id == subject.id,
                    Document.file_sha256 == file_hash,
                )
            )
            if (
                existing_doc is not None
                and not force
                and existing_doc.ingestion_status == "ready"
                and existing_doc.ingestion_version == self.INGESTION_VERSION
            ):
                return IngestionResult(
                    document_id=existing_doc.id,
                    subject_code=subject.code,
                    title=existing_doc.title,
                    skipped=True,
                    total_pages=existing_doc.total_pages,
                    total_chunks=sum(len(p.chunks) for p in existing_doc.pages),
                    total_tables=sum(len(p.tables) for p in existing_doc.pages),
                    total_assets=sum(len(p.visual_assets) for p in existing_doc.pages),
                    version_group_id=existing_doc.version_group_id or existing_doc.id,
                    version_number=getattr(existing_doc, "version_number", 1),
                    is_published=getattr(existing_doc, "is_published", True),
                )

        display_filename = Path(source_filename or file_path.name).name
        doc_title = title or (
            parent_doc.title if parent_doc is not None else Path(display_filename).stem
        )
        effective_unit_id = (
            unit.id
            if unit is not None
            else (parent_doc.unit_id if parent_doc is not None else None)
        )
        effective_doc_order = (
            doc_order
            if (parent_doc is None or doc_order != 0)
            else parent_doc.doc_order
        )
        effective_doc_type = doc_type or (
            parent_doc.doc_type if parent_doc is not None else "slides"
        )

        doc_id = existing_doc.id if existing_doc is not None else uuid.uuid4()
        if version_group_id is None:
            version_group_id = (
                existing_doc.version_group_id or doc_id if existing_doc is not None else doc_id
            )
        file_size = file_path.stat().st_size
        ws_key = (
            str(subject.workspace_id)
            if getattr(subject, "workspace_id", None) is not None
            else None
        )
        src_key = document_source_key(
            str(subject.id), str(doc_id), display_filename, workspace_id=ws_key
        )
        self.storage.save_file(src_key, file_path)

        if existing_doc is None:
            doc = Document(
                id=doc_id,
                workspace_id=getattr(subject, "workspace_id", None),
                uploaded_by_user_id=uploaded_by_user_id,
                subject_id=subject.id,
                unit_id=effective_unit_id,
                version_group_id=version_group_id,
                version_number=version_number,
                previous_version_id=previous_version_id,
                doc_order=effective_doc_order,
                title=doc_title,
                doc_type=effective_doc_type,
                source_filename=display_filename,
                source_mime_type=self._guess_mime(ext),
                file_sha256=file_hash,
                file_size_bytes=file_size,
                source_storage_key=src_key,
                ingestion_status="processing",
                ingestion_version=self.INGESTION_VERSION,
                is_published=effective_published,
            )
            session.add(doc)
            session.flush()
        else:
            doc = existing_doc
            doc.workspace_id = getattr(subject, "workspace_id", None) or doc.workspace_id
            doc.unit_id = effective_unit_id if effective_unit_id is not None else doc.unit_id
            doc.doc_order = effective_doc_order or doc.doc_order
            doc.title = doc_title
            doc.doc_type = effective_doc_type
            doc.source_filename = display_filename
            doc.file_size_bytes = file_size
            doc.source_storage_key = src_key
            doc.ingestion_status = "processing"
            doc.ingestion_version = self.INGESTION_VERSION
            doc.is_published = effective_published
            doc.version_group_id = doc.version_group_id or doc.id
            doc.pages.clear()
            session.flush()

        job = None
        if existing_job_id is not None:
            job = session.scalar(
                select(IngestionJob).where(IngestionJob.id == existing_job_id)
            )
        if job is None:
            job = IngestionJob(
                document_id=doc.id,
                status="running",
                stage="parsing",
                started_at=datetime.now(UTC),
            )
            session.add(job)
        self._commit_job_stage(session, job, "parsing")

        try:
            extracted = self._dispatch_parse(
                ext,
                file_path,
                title=doc_title,
                render_pages=render_pages and parse_images,
                strict_render=strict_render,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
                include_outputs=include_outputs,
            )
            if parse_images:
                self.vision_enricher.enrich_document(extracted)
            doc.source_mime_type = extracted.source_mime_type
            doc.total_pages = len(extracted.pages)
            doc.metadata_json = extracted.metadata_json

            total_chunks = 0
            total_tables = 0
            total_assets = 0

            for ext_page in extracted.pages:
                rendered_key: str | None = None
                if ext_page.rendered_image_bytes is not None:
                    rendered_key = page_image_key(
                        str(subject.id),
                        str(doc.id),
                        ext_page.page_number,
                        ext_page.rendered_image_ext,
                        workspace_id=ws_key,
                    )
                    self.storage.save_bytes(rendered_key, ext_page.rendered_image_bytes)

                page_row = Page(
                    document_id=doc.id,
                    page_number=ext_page.page_number,
                    slide_title=strip_nul_bytes(ext_page.slide_title),
                    section_heading=strip_nul_bytes(ext_page.section_heading),
                    raw_text=strip_nul_bytes(ext_page.raw_text) or "",
                    clean_markdown=strip_nul_bytes(ext_page.clean_markdown) or "",
                    speaker_notes=strip_nul_bytes(ext_page.speaker_notes),
                    rendered_image_key=rendered_key,
                    has_visuals=ext_page.has_visuals,
                    has_tables=ext_page.has_tables,
                    has_equations=ext_page.has_equations,
                    visual_complexity=ext_page.visual_complexity,
                    metadata_json=ext_page.metadata_json,
                )
                session.add(page_row)
                session.flush()

                for tbl in ext_page.tables:
                    session.add(
                        StructuredTable(
                            page_id=page_row.id,
                            document_id=doc.id,
                            subject_id=subject.id,
                            table_index=tbl.table_index,
                            caption=strip_nul_bytes(tbl.caption),
                            headers_json=[strip_nul_bytes(h) or "" for h in tbl.headers],
                            rows_json=[
                                [strip_nul_bytes(c) or "" for c in row] for row in tbl.rows
                            ],
                            markdown_table=strip_nul_bytes(tbl.markdown_table) or "",
                            summary_text=strip_nul_bytes(tbl.summary_text) or "",
                        )
                    )
                    total_tables += 1

                for asset in ext_page.assets:
                    a_key = asset_image_key(
                        str(subject.id),
                        str(doc.id),
                        ext_page.page_number,
                        asset.asset_index,
                        asset.image_ext,
                        workspace_id=ws_key,
                    )
                    self.storage.save_bytes(a_key, asset.image_bytes)
                    session.add(
                        VisualAsset(
                            page_id=page_row.id,
                            document_id=doc.id,
                            subject_id=subject.id,
                            asset_index=asset.asset_index,
                            asset_type=asset.asset_type,
                            title=strip_nul_bytes(asset.title),
                            description=strip_nul_bytes(asset.description),
                            extracted_latex=strip_nul_bytes(asset.extracted_latex),
                            image_storage_key=a_key,
                            bbox_json=asset.bbox_json,
                            confidence=asset.confidence,
                        )
                    )
                    total_assets += 1

                drafts = chunk_page(
                    ext_page,
                    subject_code=subject.code,
                    subject_name=subject.name,
                    doc_title=doc.title,
                    unit_title=unit.title if unit else None,
                )
                for draft in drafts:
                    session.add(
                        Chunk(
                            page_id=page_row.id,
                            document_id=doc.id,
                            subject_id=subject.id,
                            chunk_index=draft.chunk_index,
                            chunk_type=draft.chunk_type,
                            heading_path=strip_nul_bytes(draft.heading_path),
                            content=strip_nul_bytes(draft.content) or "",
                            contextual_text=strip_nul_bytes(draft.contextual_text) or "",
                            bbox_json=draft.bbox_json,
                        )
                    )
                    total_chunks += 1

            if embed and self.embedding_indexer is not None:
                self._commit_job_stage(session, job, "embedding")
                self.embedding_indexer.index_document(session, doc.id, force=True)

            doc.ingestion_status = "ready"
            job.status = "completed"
            job.stage = "done"
            job.finished_at = datetime.now(UTC)
            job.stats_json = {
                "pages": doc.total_pages,
                "chunks": total_chunks,
                "tables": total_tables,
                "assets": total_assets,
            }
            self._commit_job_stage(session, job, "done")
            session.flush()

            return IngestionResult(
                document_id=doc.id,
                job_id=job.id,
                subject_code=subject.code,
                title=doc.title,
                skipped=False,
                total_pages=doc.total_pages,
                total_chunks=total_chunks,
                total_tables=total_tables,
                total_assets=total_assets,
                version_group_id=doc.version_group_id,
                version_number=doc.version_number,
                is_published=doc.is_published,
                render_warning=extracted.metadata_json.get("render_warning"),  # type: ignore[arg-type]
            )
        except Exception as exc:
            # A concurrent delete (or another failed flush) may have invalidated this
            # transaction. Roll back before touching ORM state again, then reload the
            # rows because the document and its job may have been deleted meanwhile.
            document_id = doc.id
            job_id = job.id
            session.rollback()
            current_doc = session.get(Document, document_id)
            current_job = session.get(IngestionJob, job_id)
            if current_doc is not None:
                current_doc.ingestion_status = "failed"
            if current_job is not None:
                current_job.status = "failed"
                current_job.error_message = str(exc)
                current_job.finished_at = datetime.now(UTC)
            if current_doc is not None or current_job is not None:
                try:
                    session.flush()
                except Exception:
                    # Preserve the parsing/database error that caused this handler.
                    session.rollback()
            raise

    def _dispatch_parse(
        self,
        ext: str,
        file_path: Path,
        *,
        title: str,
        render_pages: bool,
        strict_render: bool,
        parse_images: bool = True,
        deep_extraction: bool = False,
        include_outputs: bool = True,
    ) -> ExtractedDocument:
        if ext == ".pptx":
            return self.pptx_parser.parse(  # type: ignore[attr-defined]
                file_path,
                title=title,
                render_slides=render_pages,
                strict_render=strict_render,
                parse_images=parse_images,
            )
        if ext == ".pdf":
            return self.pdf_parser.parse(  # type: ignore[attr-defined]
                file_path,
                title=title,
                render_pages=render_pages,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
            )
        if ext == ".ipynb":
            return self.ipynb_parser.parse(  # type: ignore[attr-defined]
                file_path,
                title=title,
                parse_images=parse_images,
                include_outputs=include_outputs,
            )
        if ext in IMAGE_EXTENSIONS:
            return self.image_parser.parse(  # type: ignore[attr-defined]
                file_path,
                title=title,
                parse_images=parse_images,
            )
        return self.docx_parser.parse(  # type: ignore[attr-defined]
            file_path,
            title=title,
            render_pages=render_pages,
            strict_render=strict_render,
            parse_images=parse_images,
            deep_extraction=deep_extraction,
        )

    @staticmethod
    def _guess_mime(ext: str) -> str:
        return {
            ".pdf": "application/pdf",
            ".pptx": (
                "application/vnd.openxmlformats-officedocument."
                "presentationml.presentation"
            ),
            ".docx": (
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            ),
            ".ipynb": "application/x-ipynb+json",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }[ext]
