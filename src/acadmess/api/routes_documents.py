"""REST endpoints for document upload, reprocessing, deletion, images, and asset fixes."""

import hashlib
import json
import tempfile
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import fitz
from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import JSONResponse
from PIL import Image as PILImage
from PIL import UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalApiDep, PortalContext
from acadmess.api.rate_limits import enforce_account_limit
from acadmess.api.schemas import (
    AssetOut,
    AssetUpdate,
    DocumentOut,
    DocumentUpdate,
    IngestionJobOut,
)
from acadmess.db.models import Document, IngestionJob, Page, Subject, VisualAsset
from acadmess.ingestion.image_parser import IMAGE_EXTENSIONS
from acadmess.ingestion.pipeline import IngestionResult
from acadmess.ingestion.worker import QueuedIngestionTask
from acadmess.services.workspaces import QuotaExceededError
from acadmess.storage.base import document_source_key

router = APIRouter(prefix="/api", tags=["documents"])

ALLOWED_EXTENSIONS = {".pdf", ".pptx", ".docx", ".ipynb"} | IMAGE_EXTENSIONS


def _get_scoped_document(
    ctx: PortalContext,
    session,
    document_id: uuid.UUID,
    *,
    write: bool = False,
    options: tuple = (),
) -> Document:
    stmt = (
        select(Document)
        .options(selectinload(Document.subject), *options)
        .where(Document.id == document_id)
    )
    doc = session.scalar(stmt)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found.",
        )
    ctx.assert_subject_access(doc.subject, write=write)
    if write and not ctx.can_modify_document(doc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Group members can only modify or delete documents they uploaded.",
        )
    if not ctx.include_unpublished and not getattr(doc, "is_published", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Draft documents are not accessible.",
        )
    return doc


def _doc_to_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        subject_id=doc.subject_id,
        unit_id=doc.unit_id,
        doc_order=doc.doc_order,
        title=doc.title,
        doc_type=doc.doc_type,
        source_filename=doc.source_filename,
        total_pages=doc.total_pages,
        ingestion_status=doc.ingestion_status,
        is_published=getattr(doc, "is_published", True),
        version_group_id=getattr(doc, "version_group_id", None) or doc.id,
        version_number=getattr(doc, "version_number", None) or 1,
        previous_version_id=getattr(doc, "previous_version_id", None),
        file_size_bytes=getattr(doc, "file_size_bytes", 0) or 0,
        uploaded_by_user_id=getattr(doc, "uploaded_by_user_id", None),
        metadata_json=doc.metadata_json,
        created_at=doc.created_at,
    )


def _queue_ingestion(container, job: IngestionJob, task: QueuedIngestionTask) -> None:
    """Persist task details so an isolated worker can claim the job after commit."""
    job.stats_json = {"queued_task": task.as_payload()}


def _job_to_out(job: IngestionJob, doc: Document | None = None) -> IngestionJobOut:
    public_stats = {
        key: value for key, value in (job.stats_json or {}).items() if key != "queued_task"
    }
    return IngestionJobOut(
        job_id=job.id,
        document_id=job.document_id,
        status=job.status,
        stage=job.stage,
        progress_pct=job.progress_pct,
        error_message=job.error_message,
        stats_json=public_stats,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
        total_pages=(doc.total_pages or 0) if doc is not None else 0,
        ingestion_status=doc.ingestion_status if doc is not None else job.status,
        title=doc.title if doc is not None else None,
    )


def _enforce_upload_quota(container, session, subject: Subject | None, incoming_bytes: int) -> None:
    max_file_bytes = container.settings.max_upload_mb * 1024 * 1024
    if incoming_bytes > max_file_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds max upload size of {container.settings.max_upload_mb} MB.",
        )
    ws_id = getattr(subject, "workspace_id", None) if subject is not None else None
    if ws_id is not None:
        try:
            container.workspace_service.check_upload_quota(
                session, ws_id, incoming_bytes=incoming_bytes, settings=container.settings
            )
        except QuotaExceededError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


def _reserve_upload_quota(
    container, session, subject: Subject | None, incoming_bytes: int
) -> uuid.UUID | None:
    _enforce_upload_quota(container, session, subject, incoming_bytes)
    ws_id = getattr(subject, "workspace_id", None) if subject is not None else None
    if ws_id is not None:
        try:
            container.workspace_service.reserve_upload_quota(
                session, ws_id, incoming_bytes=incoming_bytes, settings=container.settings
            )
        except QuotaExceededError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
    return ws_id


def _ensure_ingestion_capacity(container, session) -> None:
    queued = (
        session.scalar(
            select(func.count(IngestionJob.id)).where(
                IngestionJob.status.in_(["queued", "running"])
            )
        )
        or 0
    )
    if queued >= container.settings.max_queued_ingestion_jobs:
        raise HTTPException(
            status_code=429,
            detail="The ingestion queue is full. Try again later.",
            headers={"Retry-After": "30"},
        )


def _enqueue_upload_job(
    ctx: PortalContext,
    *,
    filename: str,
    staged_path: Path,
    file_size: int,
    file_hash: str,
    subject_code: str,
    university: str | None,
    unit_order: int | None,
    doc_type: str,
    doc_order: int,
    title: str | None,
    is_published: bool,
    parent_document_id: uuid.UUID | None,
    render_pages: bool,
    parse_images: bool = True,
    deep_extraction: bool = False,
    include_outputs: bool = True,
    embed: bool = True,
    force: bool = True,
) -> JSONResponse:
    if not ctx.can_edit_courses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor, owner, or admin privileges required to upload documents.",
        )
    container = ctx.container
    storage = container.get_storage()
    ext = Path(filename).suffix.lower()
    mime_map = {
        ".pdf": "application/pdf",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".ipynb": "application/x-ipynb+json",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }

    task: QueuedIngestionTask
    job_out: IngestionJobOut
    with container.session_provider() as session:
        parent_doc: Document | None = None
        if parent_document_id is not None:
            parent_doc = _get_scoped_document(ctx, session, parent_document_id, write=True)
            subject = parent_doc.subject
        else:
            subject = container.course_service.get_subject_by_code(
                session,
                subject_code,
                university=None if ctx.is_workspace_scoped else university,
                workspace_id=ctx.active_workspace_id,
            )
            ctx.assert_subject_access(subject, write=True)

        _ensure_ingestion_capacity(container, session)

        unit = None
        if unit_order is not None:
            unit = container.course_service.get_unit_by_order(
                session, subject_id=subject.id, unit_order=unit_order
            )
            if unit is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Unit order {unit_order} not found for subject {subject.code}.",
                )

        reserved_workspace_id = _reserve_upload_quota(container, session, subject, file_size)

        doc_id = uuid.uuid4()
        version_group_id = doc_id
        version_number = 1
        previous_version_id: uuid.UUID | None = None
        effective_published = is_published
        if parent_doc is not None:
            version_group_id = parent_doc.version_group_id or parent_doc.id
            if parent_doc.version_group_id is None:
                parent_doc.version_group_id = version_group_id
            versions = list(
                session.scalars(
                    select(Document)
                    .where(Document.version_group_id == version_group_id)
                    .order_by(Document.version_number.desc())
                ).all()
            )
            latest = versions[0] if versions else parent_doc
            version_number = (latest.version_number if latest else 1) + 1
            previous_version_id = latest.id if latest else parent_doc.id
            effective_published = False

        ws_key = (
            str(subject.workspace_id)
            if getattr(subject, "workspace_id", None) is not None
            else None
        )
        src_key = document_source_key(str(subject.id), str(doc_id), filename, workspace_id=ws_key)
        storage.save_file(src_key, staged_path)

        doc = Document(
            id=doc_id,
            workspace_id=getattr(subject, "workspace_id", None),
            uploaded_by_user_id=ctx.user.id if ctx.user is not None else None,
            subject_id=subject.id,
            unit_id=unit.id if unit else (parent_doc.unit_id if parent_doc else None),
            version_group_id=version_group_id,
            version_number=version_number,
            previous_version_id=previous_version_id,
            doc_order=doc_order if (parent_doc is None or doc_order != 0) else parent_doc.doc_order,
            title=title or (parent_doc.title if parent_doc else Path(filename).stem),
            doc_type=doc_type or (parent_doc.doc_type if parent_doc else "slides"),
            source_filename=filename,
            source_mime_type=mime_map.get(ext, "application/octet-stream"),
            file_sha256=file_hash,
            file_size_bytes=file_size,
            source_storage_key=src_key,
            total_pages=0,
            ingestion_status="queued",
            ingestion_version="v1",
            is_published=effective_published,
        )
        session.add(doc)
        session.flush()

        job = IngestionJob(
            document_id=doc.id,
            status="queued",
            stage="queued",
        )
        session.add(job)
        session.flush()

        task = QueuedIngestionTask(
            job_id=job.id,
            document_id=doc.id,
            subject_code=subject.code,
            university=subject.university,
            unit_order=unit_order,
            doc_type=doc.doc_type,
            doc_order=doc.doc_order,
            title=doc.title,
            is_published=doc.is_published,
            parent_document_id=parent_document_id,
            source_storage_key=src_key,
            source_filename=filename,
            workspace_id=getattr(subject, "workspace_id", None),
            uploaded_by_user_id=ctx.user.id if ctx.user is not None else None,
            render_pages=render_pages and parse_images,
            parse_images=parse_images,
            deep_extraction=deep_extraction,
            include_outputs=include_outputs,
            embed=embed,
            force=force,
            quota_reserved=reserved_workspace_id is not None,
        )
        _queue_ingestion(container, job, task)
        job_out = _job_to_out(job, doc)

    if container.settings.ingestion_mode == "inline":
        container.get_ingestion_worker().submit(task)
    return JSONResponse(
        content=job_out.model_dump(mode="json"),
        status_code=status.HTTP_202_ACCEPTED,
    )


def _set_document_published(session, doc: Document, is_published: bool) -> None:
    """Publish one version while keeping older versions in the same group unpublished."""
    if is_published:
        group_id = getattr(doc, "version_group_id", None)
        if group_id is not None:
            others = session.scalars(
                select(Document).where(
                    Document.version_group_id == group_id,
                    Document.id != doc.id,
                )
            ).all()
            for other in others:
                other.is_published = False
        doc.is_published = True
    else:
        doc.is_published = False


def _validate_archive(path: Path, ext: str, settings) -> None:
    if not zipfile.is_zipfile(path):
        raise HTTPException(
            status_code=415, detail="Uploaded Office document is not a valid ZIP package."
        )
    max_expanded_bytes = settings.max_archive_expanded_mb * 1024 * 1024
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > settings.max_archive_entries:
                raise HTTPException(
                    status_code=413, detail="Office document contains too many archive entries."
                )
            total_size = 0
            names: set[str] = set()
            for entry in entries:
                name = entry.filename
                normalized = name.replace("\\", "/")
                parts = normalized.split("/")
                if normalized.startswith("/") or ".." in parts or "\\" in name:
                    raise HTTPException(
                        status_code=415, detail="Office document contains an unsafe archive path."
                    )
                if entry.flag_bits & 0x1:
                    raise HTTPException(
                        status_code=415, detail="Encrypted Office documents are not supported."
                    )
                total_size += entry.file_size
                if total_size > max_expanded_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="Office document expands beyond the configured archive limit.",
                    )
                ratio = entry.file_size / max(1, entry.compress_size)
                if ratio > settings.max_archive_compression_ratio:
                    raise HTTPException(
                        status_code=413,
                        detail="Office document compression ratio exceeds the configured limit.",
                    )
                names.add(normalized)
                if normalized.lower().endswith("vbaproject.bin"):
                    raise HTTPException(
                        status_code=415, detail="Macro-enabled Office files are not supported."
                    )
            required = {"[Content_Types].xml"}
            required.add("word/document.xml" if ext == ".docx" else "ppt/presentation.xml")
            if not required.issubset(names):
                raise HTTPException(
                    status_code=415,
                    detail="File content does not match the selected Office document type.",
                )
    except zipfile.BadZipFile as exc:
        raise HTTPException(
            status_code=415, detail="Uploaded Office document is malformed."
        ) from exc


def _validate_upload_content(path: Path, ext: str, settings) -> None:
    with path.open("rb") as source:
        prefix = source.read(8)
    if ext == ".pdf":
        if not prefix.startswith(b"%PDF-"):
            raise HTTPException(status_code=415, detail="File content does not match PDF format.")
        try:
            document = fitz.open(path)
            try:
                if document.needs_pass:
                    raise HTTPException(status_code=415, detail="Encrypted PDFs are not supported.")
                if len(document) > settings.max_document_pages:
                    raise HTTPException(
                        status_code=413, detail="PDF exceeds the configured page limit."
                    )
            finally:
                document.close()
        except fitz.FileDataError as exc:
            raise HTTPException(status_code=415, detail="Uploaded PDF is malformed.") from exc
        return
    if ext == ".ipynb":
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(
                status_code=415, detail="Uploaded notebook is not valid JSON."
            ) from exc
        if not isinstance(payload, dict) or (
            not isinstance(payload.get("cells"), list)
            and not isinstance(payload.get("worksheets"), list)
        ):
            raise HTTPException(
                status_code=415, detail="Uploaded .ipynb is missing notebook cells."
            )
        return
    if ext in IMAGE_EXTENSIONS:
        prev_max = PILImage.MAX_IMAGE_PIXELS
        PILImage.MAX_IMAGE_PIXELS = 40_000_000
        try:
            with PILImage.open(path) as img:
                img.verify()
        except (UnidentifiedImageError, OSError, PILImage.DecompressionBombError) as exc:
            raise HTTPException(
                status_code=415, detail="Uploaded image is invalid or corrupted."
            ) from exc
        finally:
            PILImage.MAX_IMAGE_PIXELS = prev_max
        return
    _validate_archive(path, ext, settings)


@contextmanager
def _stage_validated_upload(file: UploadFile, settings):
    """Stream and bound an upload to a generated temp filename before accepting it."""
    supplied = (file.filename or "upload").replace("\\", "/")
    filename = Path(supplied).name or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Unsupported file extension {ext!r}. "
                "Allowed: .pdf, .pptx, .docx, .ipynb, .png, .jpg, .jpeg, .webp."
            ),
        )
    max_file_bytes = settings.max_upload_mb * 1024 * 1024
    with tempfile.TemporaryDirectory(prefix="acadmess_upload_stage_") as tmp_dir:
        staged_path = Path(tmp_dir) / f"upload{ext}"
        total = 0
        digest = hashlib.sha256()
        try:
            with staged_path.open("wb") as output:
                while chunk := file.file.read(settings.upload_chunk_bytes):
                    total += len(chunk)
                    if total > max_file_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f"File exceeds max upload size of {settings.max_upload_mb} MB.",
                        )
                    output.write(chunk)
                    digest.update(chunk)
            if total == 0:
                raise HTTPException(status_code=400, detail="Uploaded file is empty.")
            _validate_upload_content(staged_path, ext, settings)
            safe_stored_label = f"{Path(filename).stem[: 512 - len(ext)]}{ext}"
            yield safe_stored_label, staged_path, total, digest.hexdigest()
        except Exception:
            staged_path.unlink(missing_ok=True)
            raise


def _media_type_for_key(key: str) -> str:
    ext = key.rsplit(".", 1)[-1].lower() if "." in key else "png"
    if ext == "webp":
        return "image/webp"
    if ext in {"jpg", "jpeg"}:
        return "image/jpeg"
    return "image/png"


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    ctx: PortalApiDep,
    subject_code: str | None = None,
) -> list[DocumentOut]:
    with ctx.container.session_provider() as session:
        stmt = select(Document).order_by(Document.doc_order.asc(), Document.title.asc())
        if ctx.is_workspace_scoped:
            stmt = stmt.where(Document.workspace_id == ctx.active_workspace_id)
        if ctx.allowed_subject_ids is not None:
            if not ctx.allowed_subject_ids:
                return []
            stmt = stmt.where(Document.subject_id.in_(ctx.allowed_subject_ids))
        if not ctx.include_unpublished:
            stmt = stmt.where(Document.is_published.is_(True))
        if subject_code:
            subj = ctx.container.course_service.get_subject_by_code(
                session,
                subject_code,
                workspace_id=ctx.active_workspace_id,
            )
            ctx.assert_subject_access(subj, write=False)
            stmt = stmt.where(Document.subject_id == subj.id)
        docs = session.scalars(stmt).all()
        return [_doc_to_out(d) for d in docs]


@router.post(
    "/documents/upload",
    response_model=IngestionResult | IngestionJobOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    request: Request,
    ctx: PortalApiDep,
    file: Annotated[UploadFile, File(...)],
    subject_code: Annotated[str, Form(...)],
    university: Annotated[str | None, Form()] = None,
    unit_order: Annotated[int | None, Form()] = None,
    doc_type: Annotated[str, Form()] = "slides",
    doc_order: Annotated[int, Form()] = 0,
    title: Annotated[str | None, Form()] = None,
    is_published: Annotated[bool, Form()] = True,
    parent_document_id: Annotated[uuid.UUID | None, Form()] = None,
    async_mode: Annotated[bool, Form()] = False,
    render_pages: Annotated[bool, Form()] = True,
    parse_images: Annotated[bool, Form()] = True,
    deep_extraction: Annotated[bool, Form()] = False,
    include_outputs: Annotated[bool, Form()] = True,
    embed: Annotated[bool, Form()] = True,
    force: Annotated[bool, Form()] = False,
) -> IngestionResult | JSONResponse:
    if ctx.user is not None:
        enforce_account_limit(request, "ingestion", str(ctx.user.id))
    if not ctx.can_edit_courses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor, owner, or admin privileges required to upload documents.",
        )
    if (
        ctx.active_workspace is not None
        and ctx.active_workspace.kind == "group"
        and getattr(ctx.active_workspace, "require_publish_approval", False)
        and ctx.role != "owner"
    ):
        is_published = False
    with _stage_validated_upload(file, ctx.container.settings) as (
        filename,
        staged,
        file_size,
        file_hash,
    ):
        if async_mode:
            return _enqueue_upload_job(
                ctx,
                filename=filename,
                staged_path=staged,
                file_size=file_size,
                file_hash=file_hash,
                subject_code=subject_code,
                university=university,
                unit_order=unit_order,
                doc_type=doc_type,
                doc_order=doc_order,
                title=title,
                is_published=is_published,
                parent_document_id=parent_document_id,
                render_pages=render_pages and parse_images,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
                include_outputs=include_outputs,
                embed=embed,
                force=force,
            )

        container = ctx.container
        service = container.get_ingestion_service(with_embeddings=embed)
        with container.session_provider() as session:
            if parent_document_id is not None:
                pdoc = _get_scoped_document(ctx, session, parent_document_id, write=True)
                subj = pdoc.subject
            else:
                subj = container.course_service.get_subject_by_code(
                    session,
                    subject_code,
                    university=None if ctx.is_workspace_scoped else university,
                    workspace_id=ctx.active_workspace_id,
                )
                ctx.assert_subject_access(subj, write=True)
            reserved_workspace_id = _reserve_upload_quota(container, session, subj, file_size)
            try:
                result = service.ingest_file(
                    session,
                    staged,
                    subject_code=subj.code if subj else subject_code,
                    university=subj.university if subj else university,
                    workspace_id=(
                        getattr(subj, "workspace_id", None) if subj else ctx.active_workspace_id
                    ),
                    unit_order=unit_order,
                    doc_type=doc_type,
                    doc_order=doc_order,
                    title=title,
                    is_published=is_published,
                    uploaded_by_user_id=ctx.user.id if ctx.user is not None else None,
                    parent_document_id=parent_document_id,
                    render_pages=render_pages and parse_images,
                    parse_images=parse_images,
                    deep_extraction=deep_extraction,
                    include_outputs=include_outputs,
                    embed=embed,
                    force=force,
                    source_filename=filename,
                )
                if reserved_workspace_id is not None:
                    container.workspace_service.release_upload_reservation(
                        session, reserved_workspace_id, reserved_bytes=file_size
                    )
                return result
            except QuotaExceededError as exc:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/documents/{document_id}/versions",
    response_model=IngestionResult | IngestionJobOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_document_version(
    document_id: uuid.UUID,
    request: Request,
    ctx: PortalApiDep,
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str | None, Form()] = None,
    async_mode: Annotated[bool, Form()] = False,
    render_pages: Annotated[bool, Form()] = True,
    parse_images: Annotated[bool, Form()] = True,
    deep_extraction: Annotated[bool, Form()] = False,
    include_outputs: Annotated[bool, Form()] = True,
    embed: Annotated[bool, Form()] = True,
    force: Annotated[bool, Form()] = False,
) -> IngestionResult | JSONResponse:
    if ctx.user is not None:
        enforce_account_limit(request, "ingestion", str(ctx.user.id))
    """Upload a new Draft version of an existing document without touching the live version."""
    if not ctx.can_edit_courses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor, owner, or admin privileges required to upload versions.",
        )
    with _stage_validated_upload(file, ctx.container.settings) as (
        filename,
        staged,
        file_size,
        file_hash,
    ):
        if async_mode:
            return _enqueue_upload_job(
                ctx,
                filename=filename,
                staged_path=staged,
                file_size=file_size,
                file_hash=file_hash,
                subject_code="",
                university=None,
                unit_order=None,
                doc_type="",
                doc_order=0,
                title=title,
                is_published=False,
                parent_document_id=document_id,
                render_pages=render_pages and parse_images,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
                include_outputs=include_outputs,
                embed=embed,
                force=force,
            )
        container = ctx.container
        service = container.get_ingestion_service(with_embeddings=embed)
        with container.session_provider() as session:
            parent_doc = _get_scoped_document(ctx, session, document_id, write=True)
            reserved_workspace_id = _reserve_upload_quota(
                container, session, parent_doc.subject, file_size
            )
            try:
                result = service.ingest_file(
                    session,
                    staged,
                    subject_code=parent_doc.subject.code,
                    university=parent_doc.subject.university,
                    workspace_id=getattr(parent_doc.subject, "workspace_id", None),
                    doc_type=parent_doc.doc_type,
                    doc_order=parent_doc.doc_order,
                    title=title or parent_doc.title,
                    is_published=False,
                    uploaded_by_user_id=ctx.user.id if ctx.user is not None else None,
                    parent_document_id=document_id,
                    render_pages=render_pages and parse_images,
                    parse_images=parse_images,
                    deep_extraction=deep_extraction,
                    include_outputs=include_outputs,
                    embed=embed,
                    force=force,
                    source_filename=filename,
                )
                if reserved_workspace_id is not None:
                    container.workspace_service.release_upload_reservation(
                        session, reserved_workspace_id, reserved_bytes=file_size
                    )
                return result
            except QuotaExceededError as exc:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
                ) from exc


@router.get("/documents/{document_id}/versions", response_model=list[DocumentOut])
def list_document_versions(
    document_id: uuid.UUID,
    ctx: PortalApiDep,
) -> list[DocumentOut]:
    """List all versions in the same version group (newest first)."""
    with ctx.container.session_provider() as session:
        doc = _get_scoped_document(ctx, session, document_id, write=False)
        group_id = getattr(doc, "version_group_id", None)
        if group_id is None:
            return [_doc_to_out(doc)]
        stmt = (
            select(Document)
            .where(Document.version_group_id == group_id)
            .order_by(Document.version_number.desc(), Document.created_at.desc())
        )
        if not ctx.include_unpublished:
            stmt = stmt.where(Document.is_published.is_(True))
        versions = session.scalars(stmt).all()
        return [_doc_to_out(v) for v in versions]


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: uuid.UUID,
    ctx: PortalApiDep,
) -> DocumentOut:
    with ctx.container.session_provider() as session:
        doc = _get_scoped_document(ctx, session, document_id, write=False)
        return _doc_to_out(doc)


@router.patch("/documents/{document_id}", response_model=DocumentOut)
def update_document(
    document_id: uuid.UUID,
    payload: DocumentUpdate,
    ctx: PortalApiDep,
) -> DocumentOut:
    with ctx.container.session_provider() as session:
        doc = _get_scoped_document(ctx, session, document_id, write=True)
        if "unit_id" in payload.model_fields_set:
            doc.unit_id = payload.unit_id
        if payload.doc_order is not None:
            doc.doc_order = payload.doc_order
        if payload.title is not None:
            doc.title = payload.title.strip()
        if payload.is_published is not None:
            if (
                payload.is_published
                and ctx.active_workspace is not None
                and ctx.active_workspace.kind == "group"
                and getattr(ctx.active_workspace, "require_publish_approval", False)
                and ctx.role != "owner"
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Group leader approval is required to publish documents.",
                )
            if payload.is_published and (
                doc.ingestion_status != "ready" or (doc.total_pages or 0) <= 0
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "Only ready documents with parsed pages can be published. "
                        "Reprocess the document first."
                    ),
                )
            _set_document_published(session, doc, payload.is_published)
        session.flush()
        return _doc_to_out(doc)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    ctx: PortalApiDep,
) -> Response:
    storage = ctx.container.get_storage()
    with ctx.container.session_provider() as session:
        doc = _get_scoped_document(
            ctx,
            session,
            document_id,
            write=True,
            options=(selectinload(Document.pages).selectinload(Page.visual_assets),),
        )

        keys_to_delete: list[str] = [doc.source_storage_key]
        for page in doc.pages:
            if page.rendered_image_key:
                keys_to_delete.append(page.rendered_image_key)
            for asset in page.visual_assets:
                if asset.image_storage_key:
                    keys_to_delete.append(asset.image_storage_key)

        children = session.scalars(
            select(Document).where(Document.previous_version_id == doc.id)
        ).all()
        for child in children:
            child.previous_version_id = doc.previous_version_id
        session.delete(doc)
        session.flush()

    for key in keys_to_delete:
        try:
            storage.delete(key)
        except ValueError:
            pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/documents/{document_id}/reprocess",
    response_model=IngestionResult | IngestionJobOut,
)
def reprocess_document(
    document_id: uuid.UUID,
    request: Request,
    ctx: PortalApiDep,
    render_pages: bool = True,
    parse_images: bool = True,
    deep_extraction: bool = False,
    include_outputs: bool = True,
    embed: bool = True,
    async_mode: bool = False,
) -> IngestionResult | JSONResponse:
    if ctx.user is not None:
        enforce_account_limit(request, "ingestion", str(ctx.user.id))
    if not ctx.can_edit_courses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor, owner, or admin privileges required to reprocess documents.",
        )
    container = ctx.container
    storage = container.get_storage()
    service = container.get_ingestion_service(with_embeddings=embed)
    with container.session_provider() as session:
        doc = _get_scoped_document(
            ctx,
            session,
            document_id,
            write=True,
            options=(selectinload(Document.unit),),
        )
        subj_code = doc.subject.code
        uni = doc.subject.university
        ws_id = getattr(doc.subject, "workspace_id", None)
        unit_order = doc.unit.unit_order if doc.unit else None
        doc_type = doc.doc_type
        doc_order = doc.doc_order
        title = doc.title
        filename = doc.source_filename
        src_key = doc.source_storage_key
        is_pub = getattr(doc, "is_published", True)

        if async_mode:
            _ensure_ingestion_capacity(container, session)
            doc.ingestion_status = "queued"
            job = IngestionJob(
                document_id=doc.id,
                status="queued",
                stage="queued",
            )
            session.add(job)
            session.flush()
            task = QueuedIngestionTask(
                job_id=job.id,
                document_id=doc.id,
                subject_code=subj_code,
                university=uni,
                workspace_id=ws_id,
                unit_order=unit_order,
                doc_type=doc_type,
                doc_order=doc_order,
                title=title,
                is_published=is_pub,
                parent_document_id=None,
                source_storage_key=src_key,
                source_filename=filename,
                render_pages=render_pages and parse_images,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
                include_outputs=include_outputs,
                embed=embed,
                force=True,
            )
            _queue_ingestion(container, job, task)
            job_out = _job_to_out(job, doc)
        else:
            source_bytes = storage.read_bytes(src_key)

    if async_mode:
        if container.settings.ingestion_mode == "inline":
            container.get_ingestion_worker().submit(task)
        return JSONResponse(
            content=job_out.model_dump(mode="json"),
            status_code=status.HTTP_202_ACCEPTED,
        )

    with tempfile.TemporaryDirectory(prefix="acadmess_reprocess_") as tmp_dir:
        staged = Path(tmp_dir) / filename
        staged.write_bytes(source_bytes)
        with container.session_provider() as session:
            return service.ingest_file(
                session,
                staged,
                subject_code=subj_code,
                university=uni,
                workspace_id=ws_id,
                unit_order=unit_order,
                doc_type=doc_type,
                doc_order=doc_order,
                title=title,
                is_published=is_pub,
                render_pages=render_pages and parse_images,
                parse_images=parse_images,
                deep_extraction=deep_extraction,
                include_outputs=include_outputs,
                embed=embed,
                force=True,
            )


@router.get("/jobs", response_model=list[IngestionJobOut])
def list_ingestion_jobs(
    ctx: PortalApiDep,
    limit: int = 20,
    document_id: uuid.UUID | None = None,
) -> list[IngestionJobOut]:
    """List recent background ingestion jobs scoped to the active workspace."""
    with ctx.container.session_provider() as session:
        stmt = (
            select(IngestionJob)
            .options(selectinload(IngestionJob.document).selectinload(Document.subject))
            .order_by(IngestionJob.created_at.desc())
            .limit(max(1, min(limit, 100)))
        )
        if document_id is not None:
            stmt = stmt.where(IngestionJob.document_id == document_id)
        jobs = session.scalars(stmt).all()
        filtered: list[IngestionJobOut] = []
        for j in jobs:
            jdoc = getattr(j, "document", None)
            if jdoc is not None and (
                ctx.is_workspace_scoped or ctx.allowed_subject_ids is not None
            ):
                if getattr(jdoc, "subject", None) is None:
                    continue
                if ctx.is_workspace_scoped and jdoc.workspace_id != ctx.active_workspace_id:
                    continue
                if (
                    ctx.allowed_subject_ids is not None
                    and jdoc.subject_id not in ctx.allowed_subject_ids
                ):
                    continue
            filtered.append(_job_to_out(j, jdoc))
        return filtered


@router.get("/jobs/{job_id}", response_model=IngestionJobOut)
def get_ingestion_job(
    job_id: uuid.UUID,
    ctx: PortalApiDep,
) -> IngestionJobOut:
    """Return status and progress stage for a single IngestionJob."""
    with ctx.container.session_provider() as session:
        job = session.scalar(
            select(IngestionJob)
            .options(selectinload(IngestionJob.document).selectinload(Document.subject))
            .where(IngestionJob.id == job_id)
        )
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"IngestionJob {job_id} not found.",
            )
        jdoc = getattr(job, "document", None)
        if jdoc is not None and (ctx.is_workspace_scoped or ctx.allowed_subject_ids is not None):
            ctx.assert_subject_access(getattr(jdoc, "subject", None), write=False)
        return _job_to_out(job, jdoc)


@router.get("/pages/{page_id}/image")
def get_page_image(
    page_id: uuid.UUID,
    ctx: PortalApiDep,
) -> Response:
    storage = ctx.container.get_storage()
    with ctx.container.session_provider() as session:
        page = session.scalar(
            select(Page)
            .options(selectinload(Page.document).selectinload(Document.subject))
            .where(Page.id == page_id)
        )
        if page is None or not page.rendered_image_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Rendered image not found for page {page_id}.",
            )
        pdoc = getattr(page, "document", None)
        if (
            ctx.is_workspace_scoped
            or ctx.allowed_subject_ids is not None
            or not ctx.can_edit_courses
        ):
            ctx.assert_subject_access(getattr(pdoc, "subject", None), write=False)
            if not ctx.include_unpublished and not getattr(pdoc, "is_published", True):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Draft slide images are not accessible.",
                )
        key = page.rendered_image_key
    data = storage.read_bytes(key)
    return Response(content=data, media_type=_media_type_for_key(key))


@router.get("/assets/{asset_id}/image")
def get_asset_image(
    asset_id: uuid.UUID,
    ctx: PortalApiDep,
) -> Response:
    storage = ctx.container.get_storage()
    with ctx.container.session_provider() as session:
        asset = session.scalar(
            select(VisualAsset)
            .options(
                selectinload(VisualAsset.page)
                .selectinload(Page.document)
                .selectinload(Document.subject)
            )
            .where(VisualAsset.id == asset_id)
        )
        if asset is None or not asset.image_storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Asset image not found for {asset_id}.",
            )
        apage = getattr(asset, "page", None)
        adoc = getattr(apage, "document", None) if apage is not None else None
        if (
            ctx.is_workspace_scoped
            or ctx.allowed_subject_ids is not None
            or not ctx.can_edit_courses
        ):
            ctx.assert_subject_access(getattr(adoc, "subject", None), write=False)
            if not ctx.include_unpublished and not getattr(adoc, "is_published", True):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Draft asset images are not accessible.",
                )
        key = asset.image_storage_key
    data = storage.read_bytes(key)
    return Response(content=data, media_type=_media_type_for_key(key))


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(
    asset_id: uuid.UUID,
    payload: AssetUpdate,
    ctx: PortalApiDep,
) -> AssetOut:
    if not ctx.can_edit_courses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor, owner, or admin privileges required to edit visual assets.",
        )
    with ctx.container.session_provider() as session:
        asset = session.scalar(
            select(VisualAsset)
            .options(
                selectinload(VisualAsset.page)
                .selectinload(Page.document)
                .selectinload(Document.subject)
            )
            .where(VisualAsset.id == asset_id)
        )
        if asset is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"VisualAsset {asset_id} not found.",
            )
        if ctx.is_workspace_scoped or ctx.allowed_subject_ids is not None:
            apage = getattr(asset, "page", None)
            adoc = getattr(apage, "document", None) if apage is not None else None
            ctx.assert_subject_access(getattr(adoc, "subject", None), write=True)
            if adoc is not None and not ctx.can_modify_document(adoc):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Group members can only edit visual assets on their own uploads.",
                )

        if payload.asset_type is not None:
            asset.asset_type = payload.asset_type
        if "title" in payload.model_fields_set:
            asset.title = payload.title
        if payload.description is not None:
            asset.description = payload.description
        if "extracted_latex" in payload.model_fields_set:
            asset.extracted_latex = payload.extracted_latex
        if payload.confidence is not None:
            asset.confidence = payload.confidence

        if payload.reembed:
            text_parts = [
                p.strip()
                for p in (asset.title or "", asset.description, asset.extracted_latex or "")
                if p and p.strip()
            ]
            if text_parts:
                embedder = ctx.container.get_embedding_provider()
                asset.embedding = embedder.embed_documents(["\n".join(text_parts)])[0]

        session.flush()
        return AssetOut(
            id=asset.id,
            page_id=asset.page_id,
            asset_index=asset.asset_index,
            asset_type=asset.asset_type,
            title=asset.title,
            description=asset.description,
            extracted_latex=asset.extracted_latex,
            confidence=asset.confidence,
            image_storage_key=asset.image_storage_key,
        )


@router.get("/subjects/{code}/documents", response_model=list[DocumentOut])
def list_subject_documents(
    code: str,
    ctx: PortalApiDep,
) -> list[DocumentOut]:
    with ctx.container.session_provider() as session:
        subj = ctx.container.course_service.get_subject_by_code(
            session,
            code,
            workspace_id=ctx.active_workspace_id,
        )
        ctx.assert_subject_access(subj, write=False)
        docs = [
            d for d in subj.documents if ctx.include_unpublished or getattr(d, "is_published", True)
        ]
        return [_doc_to_out(d) for d in sorted(docs, key=lambda doc: (doc.doc_order, doc.title))]
