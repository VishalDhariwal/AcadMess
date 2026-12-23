"""REST endpoints for Quick Upload (no-RAG standalone documents)."""

import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalApiDep, PortalContext
from acadmess.api.rate_limits import enforce_account_limit
from acadmess.api.routes_documents import _media_type_for_key, _stage_validated_upload
from acadmess.db.models import QuickDocument, QuickPage
from acadmess.ingestion.quick_pipeline import build_quick_ingestion_service

router = APIRouter(prefix="/api/quick", tags=["quick-upload"])


class QuickDocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    source_filename: str
    source_mime_type: str
    file_ext: str
    file_size_bytes: int
    total_pages: int
    ingestion_status: str
    error_message: str | None = None
    is_published: bool
    created_at: datetime


class QuickDocumentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=512)
    is_published: bool | None = None


def _quick_to_out(doc: QuickDocument) -> QuickDocumentOut:
    return QuickDocumentOut(
        id=doc.id,
        title=doc.title,
        source_filename=doc.source_filename,
        source_mime_type=doc.source_mime_type,
        file_ext=doc.file_ext,
        file_size_bytes=doc.file_size_bytes,
        total_pages=doc.total_pages,
        ingestion_status=doc.ingestion_status,
        error_message=doc.error_message,
        is_published=doc.is_published,
        created_at=doc.created_at,
    )


def _get_scoped_quick_doc(
    ctx: PortalContext, session, doc_id: uuid.UUID, *, write: bool = False
) -> QuickDocument:
    doc = session.scalar(
        select(QuickDocument)
        .options(selectinload(QuickDocument.pages))
        .where(QuickDocument.id == doc_id)
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Quick document {doc_id} not found.",
        )
    if ctx.active_workspace_id is not None and doc.workspace_id != ctx.active_workspace_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    if write and not ctx.can_edit_courses:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Write access required.")
    if not ctx.include_unpublished and not doc.is_published:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Draft documents are not accessible.",
        )
    return doc


@router.get("", response_model=list[QuickDocumentOut])
def list_quick_documents_api(ctx: PortalApiDep) -> list[QuickDocumentOut]:
    with ctx.container.session_provider() as session:
        stmt = select(QuickDocument).order_by(QuickDocument.created_at.desc())
        if ctx.active_workspace_id is not None:
            stmt = stmt.where(QuickDocument.workspace_id == ctx.active_workspace_id)
        if not ctx.include_unpublished:
            stmt = stmt.where(QuickDocument.is_published.is_(True))
        docs = session.scalars(stmt).all()
        return [_quick_to_out(d) for d in docs]


@router.post("/upload", response_model=QuickDocumentOut, status_code=status.HTTP_201_CREATED)
def upload_quick_document(
    request: Request,
    ctx: PortalApiDep,
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str | None, Form()] = None,
    is_published: Annotated[bool, Form()] = True,
    parse_images: Annotated[bool, Form()] = True,
    deep_extraction: Annotated[bool, Form()] = False,
    include_outputs: Annotated[bool, Form()] = True,
) -> QuickDocumentOut:
    if ctx.user is not None:
        enforce_account_limit(request, "ingestion", str(ctx.user.id))
    if not ctx.can_edit_courses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner or editor privileges required to upload documents.",
        )

    with _stage_validated_upload(file, ctx.container.settings) as (
        filename,
        staged,
        file_size,
        file_hash,
    ):
        service = build_quick_ingestion_service(ctx.container.settings)
        with ctx.container.session_provider() as session:
            try:
                qdoc = service.process_file(
                    session,
                    staged,
                    source_filename=filename,
                    file_hash=file_hash,
                    file_size=file_size,
                    title=(title or "").strip() or Path(filename).stem,
                    workspace_id=ctx.active_workspace_id,
                    uploaded_by_user_id=ctx.user.id if ctx.user is not None else None,
                    is_published=is_published,
                    parse_images=parse_images,
                    deep_extraction=deep_extraction,
                    include_outputs=include_outputs,
                )
                return _quick_to_out(qdoc)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{doc_id}", response_model=QuickDocumentOut)
def get_quick_document_api(doc_id: uuid.UUID, ctx: PortalApiDep) -> QuickDocumentOut:
    with ctx.container.session_provider() as session:
        doc = _get_scoped_quick_doc(ctx, session, doc_id, write=False)
        return _quick_to_out(doc)


@router.patch("/{doc_id}", response_model=QuickDocumentOut)
def update_quick_document_api(
    doc_id: uuid.UUID, payload: QuickDocumentUpdate, ctx: PortalApiDep
) -> QuickDocumentOut:
    with ctx.container.session_provider() as session:
        doc = _get_scoped_quick_doc(ctx, session, doc_id, write=True)
        if payload.title is not None:
            cleaned = payload.title.strip()
            if not cleaned:
                raise HTTPException(status_code=400, detail="Title cannot be empty.")
            doc.title = cleaned
        if payload.is_published is not None:
            doc.is_published = payload.is_published
        session.flush()
        return _quick_to_out(doc)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quick_document_api(doc_id: uuid.UUID, ctx: PortalApiDep) -> Response:
    storage = ctx.container.get_storage()
    with ctx.container.session_provider() as session:
        doc = _get_scoped_quick_doc(ctx, session, doc_id, write=True)
        keys_to_delete = [doc.source_storage_key]
        for p in doc.pages:
            if p.rendered_image_key:
                keys_to_delete.append(p.rendered_image_key)
            for asset in (p.metadata_json or {}).get("assets", []):
                if isinstance(asset, dict) and asset.get("image_key"):
                    keys_to_delete.append(str(asset["image_key"]))
        session.delete(doc)
        session.flush()
    for key in keys_to_delete:
        try:
            storage.delete(key)
        except Exception:
            pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{doc_id}/pages/{page_number}/image")
def get_quick_page_image_api(
    doc_id: uuid.UUID, page_number: int, ctx: PortalApiDep
) -> Response:
    storage = ctx.container.get_storage()
    with ctx.container.session_provider() as session:
        doc = _get_scoped_quick_doc(ctx, session, doc_id, write=False)
        page = session.scalar(
            select(QuickPage).where(
                QuickPage.quick_document_id == doc.id,
                QuickPage.page_number == page_number,
            )
        )
        if page is None or not page.rendered_image_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Rendered page image not found.",
            )
        raw_bytes = storage.read_bytes(page.rendered_image_key)
        return Response(
            content=raw_bytes,
            media_type=_media_type_for_key(page.rendered_image_key),
            headers={"Cache-Control": "private, max-age=3600"},
        )


@router.get("/{doc_id}/pages/{page_number}/assets/{asset_index}/image")
def get_quick_page_asset_image_api(
    doc_id: uuid.UUID, page_number: int, asset_index: int, ctx: PortalApiDep
) -> Response:
    storage = ctx.container.get_storage()
    with ctx.container.session_provider() as session:
        doc = _get_scoped_quick_doc(ctx, session, doc_id, write=False)
        page = session.scalar(
            select(QuickPage).where(
                QuickPage.quick_document_id == doc.id,
                QuickPage.page_number == page_number,
            )
        )
        if page is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found.")
        assets = (page.metadata_json or {}).get("assets", [])
        match = next(
            (a for a in assets if isinstance(a, dict) and a.get("asset_index") == asset_index),
            None,
        )
        if not match or not match.get("image_key"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Extracted figure image not found.",
            )
        key = str(match["image_key"])
        raw_bytes = storage.read_bytes(key)
        return Response(
            content=raw_bytes,
            media_type=_media_type_for_key(key),
            headers={"Cache-Control": "private, max-age=3600"},
        )
