"""REST endpoints for document upload, reprocessing, deletion, images, and asset fixes."""

import tempfile
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import AdminApiDep
from acadmess.api.schemas import AssetOut, AssetUpdate, DocumentOut, DocumentUpdate
from acadmess.db.models import Document, Page, Subject, VisualAsset
from acadmess.ingestion.pipeline import IngestionResult

router = APIRouter(prefix="/api", tags=["documents"])

ALLOWED_EXTENSIONS = {".pdf", ".pptx", ".docx"}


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
        metadata_json=doc.metadata_json,
        created_at=doc.created_at,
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


def _read_validated_upload(file: UploadFile) -> tuple[str, bytes]:
    filename = Path(file.filename or "upload").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file extension {ext!r}. Allowed: .pdf, .pptx, or .docx.",
        )
    return filename, file.file.read()


def _media_type_for_key(key: str) -> str:
    ext = key.rsplit(".", 1)[-1].lower() if "." in key else "png"
    if ext == "webp":
        return "image/webp"
    if ext in {"jpg", "jpeg"}:
        return "image/jpeg"
    return "image/png"


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    container: AdminApiDep,
    subject_code: str | None = None,
) -> list[DocumentOut]:
    with container.session_provider() as session:
        stmt = select(Document).order_by(Document.doc_order.asc(), Document.title.asc())
        if subject_code:
            subj = container.course_service.get_subject_by_code(session, subject_code)
            if subj is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Subject {subject_code!r} not found.",
                )
            stmt = stmt.where(Document.subject_id == subj.id)
        docs = session.scalars(stmt).all()
        return [_doc_to_out(d) for d in docs]


@router.post(
    "/documents/upload",
    response_model=IngestionResult,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    container: AdminApiDep,
    file: Annotated[UploadFile, File(...)],
    subject_code: Annotated[str, Form(...)],
    university: Annotated[str | None, Form()] = None,
    unit_order: Annotated[int | None, Form()] = None,
    doc_type: Annotated[str, Form()] = "slides",
    doc_order: Annotated[int, Form()] = 0,
    title: Annotated[str | None, Form()] = None,
    is_published: Annotated[bool, Form()] = True,
    parent_document_id: Annotated[uuid.UUID | None, Form()] = None,
    render_pages: Annotated[bool, Form()] = True,
    embed: Annotated[bool, Form()] = True,
    force: Annotated[bool, Form()] = False,
) -> IngestionResult:
    filename = Path(file.filename or "upload").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file extension {ext!r}. Allowed: .pdf, .pptx, .docx.",
        )

    payload = file.file.read()
    service = container.get_ingestion_service(with_embeddings=embed)

    with tempfile.TemporaryDirectory(prefix="acadmess_upload_") as tmp_dir:
        staged = Path(tmp_dir) / filename
        staged.write_bytes(payload)
        with container.session_provider() as session:
            try:
                return service.ingest_file(
                    session,
                    staged,
                    subject_code=subject_code,
                    university=university,
                    unit_order=unit_order,
                    doc_type=doc_type,
                    doc_order=doc_order,
                    title=title,
                    is_published=is_published,
                    parent_document_id=parent_document_id,
                    render_pages=render_pages,
                    embed=embed,
                    force=force,
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
                ) from exc


@router.post(
    "/documents/{document_id}/versions",
    response_model=IngestionResult,
    status_code=status.HTTP_201_CREATED,
)
def upload_document_version(
    document_id: uuid.UUID,
    container: AdminApiDep,
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str | None, Form()] = None,
    render_pages: Annotated[bool, Form()] = True,
    embed: Annotated[bool, Form()] = True,
    force: Annotated[bool, Form()] = False,
) -> IngestionResult:
    """Upload a new Draft version of an existing document without touching the live version."""
    filename, payload = _read_validated_upload(file)
    service = container.get_ingestion_service(with_embeddings=embed)

    with tempfile.TemporaryDirectory(prefix="acadmess_version_") as tmp_dir:
        staged = Path(tmp_dir) / filename
        staged.write_bytes(payload)
        with container.session_provider() as session:
            parent_doc = session.scalar(select(Document).where(Document.id == document_id))
            if parent_doc is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Document {document_id} not found.",
                )
            try:
                return service.ingest_file(
                    session,
                    staged,
                    subject_code=parent_doc.subject.code,
                    university=parent_doc.subject.university,
                    doc_type=parent_doc.doc_type,
                    doc_order=parent_doc.doc_order,
                    title=title or parent_doc.title,
                    is_published=False,
                    parent_document_id=document_id,
                    render_pages=render_pages,
                    embed=embed,
                    force=force,
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
                ) from exc


@router.get("/documents/{document_id}/versions", response_model=list[DocumentOut])
def list_document_versions(
    document_id: uuid.UUID,
    container: AdminApiDep,
) -> list[DocumentOut]:
    """List all versions in the same version group (newest first)."""
    with container.session_provider() as session:
        doc = session.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document {document_id} not found.",
            )
        group_id = getattr(doc, "version_group_id", None)
        if group_id is None:
            return [_doc_to_out(doc)]
        versions = session.scalars(
            select(Document)
            .where(Document.version_group_id == group_id)
            .order_by(Document.version_number.desc(), Document.created_at.desc())
        ).all()
        return [_doc_to_out(v) for v in versions]


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: uuid.UUID,
    container: AdminApiDep,
) -> DocumentOut:
    with container.session_provider() as session:
        doc = session.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document {document_id} not found.",
            )
        return _doc_to_out(doc)


@router.patch("/documents/{document_id}", response_model=DocumentOut)
def update_document(
    document_id: uuid.UUID,
    payload: DocumentUpdate,
    container: AdminApiDep,
) -> DocumentOut:
    with container.session_provider() as session:
        doc = session.scalar(select(Document).where(Document.id == document_id))
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document {document_id} not found.",
            )
        if "unit_id" in payload.model_fields_set:
            doc.unit_id = payload.unit_id
        if payload.doc_order is not None:
            doc.doc_order = payload.doc_order
        if payload.title is not None:
            doc.title = payload.title.strip()
        if payload.is_published is not None:
            _set_document_published(session, doc, payload.is_published)
        session.flush()
        return _doc_to_out(doc)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    container: AdminApiDep,
) -> Response:
    storage = container.get_storage()
    with container.session_provider() as session:
        doc = session.scalar(
            select(Document)
            .options(selectinload(Document.pages).selectinload(Page.visual_assets))
            .where(Document.id == document_id)
        )
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document {document_id} not found.",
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


@router.post("/documents/{document_id}/reprocess", response_model=IngestionResult)
def reprocess_document(
    document_id: uuid.UUID,
    container: AdminApiDep,
    render_pages: bool = True,
    embed: bool = True,
) -> IngestionResult:
    storage = container.get_storage()
    service = container.get_ingestion_service(with_embeddings=embed)
    with container.session_provider() as session:
        doc = session.scalar(
            select(Document)
            .options(selectinload(Document.subject), selectinload(Document.unit))
            .where(Document.id == document_id)
        )
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document {document_id} not found.",
            )
        source_bytes = storage.read_bytes(doc.source_storage_key)
        subj_code = doc.subject.code
        unit_order = doc.unit.unit_order if doc.unit else None
        doc_type = doc.doc_type
        doc_order = doc.doc_order
        title = doc.title
        filename = doc.source_filename

    with tempfile.TemporaryDirectory(prefix="acadmess_reprocess_") as tmp_dir:
        staged = Path(tmp_dir) / filename
        staged.write_bytes(source_bytes)
        with container.session_provider() as session:
            return service.ingest_file(
                session,
                staged,
                subject_code=subj_code,
                unit_order=unit_order,
                doc_type=doc_type,
                doc_order=doc_order,
                title=title,
                render_pages=render_pages,
                embed=embed,
                force=True,
            )


@router.get("/pages/{page_id}/image")
def get_page_image(
    page_id: uuid.UUID,
    container: AdminApiDep,
) -> Response:
    storage = container.get_storage()
    with container.session_provider() as session:
        page = session.scalar(select(Page).where(Page.id == page_id))
        if page is None or not page.rendered_image_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Rendered image not found for page {page_id}.",
            )
        key = page.rendered_image_key
    data = storage.read_bytes(key)
    return Response(content=data, media_type=_media_type_for_key(key))


@router.get("/assets/{asset_id}/image")
def get_asset_image(
    asset_id: uuid.UUID,
    container: AdminApiDep,
) -> Response:
    storage = container.get_storage()
    with container.session_provider() as session:
        asset = session.scalar(select(VisualAsset).where(VisualAsset.id == asset_id))
        if asset is None or not asset.image_storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Asset image not found for {asset_id}.",
            )
        key = asset.image_storage_key
    data = storage.read_bytes(key)
    return Response(content=data, media_type=_media_type_for_key(key))


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(
    asset_id: uuid.UUID,
    payload: AssetUpdate,
    container: AdminApiDep,
) -> AssetOut:
    with container.session_provider() as session:
        asset = session.scalar(select(VisualAsset).where(VisualAsset.id == asset_id))
        if asset is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"VisualAsset {asset_id} not found.",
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
                embedder = container.get_embedding_provider()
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
    container: AdminApiDep,
) -> list[DocumentOut]:
    with container.session_provider() as session:
        subj = session.scalar(
            select(Subject)
            .options(selectinload(Subject.documents))
            .where(Subject.code == code.strip().upper())
        )
        if subj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=f"Subject {code!r} not found."
            )
        return [
            _doc_to_out(d)
            for d in sorted(subj.documents, key=lambda doc: (doc.doc_order, doc.title))
        ]
