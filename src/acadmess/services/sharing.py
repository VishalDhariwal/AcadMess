"""Clone already-indexed Personal Workspace documents into a Study Group workspace."""

import tempfile
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from acadmess.db.models import (
    Chunk,
    Document,
    Page,
    StructuredTable,
    Subject,
    User,
    VisualAsset,
)
from acadmess.services.workspaces import WorkspaceService
from acadmess.storage.base import (
    StorageBackend,
    asset_image_key,
    document_source_key,
    page_image_key,
)


def share_personal_document_to_group(
    session: Session,
    storage: StorageBackend,
    workspace_service: WorkspaceService,
    *,
    source_document_id: uuid.UUID,
    target_group_id: uuid.UUID,
    actor_user: User,
    actor_role: str,
    target_subject_code: str | None = None,
    target_subject_name: str | None = None,
    publish: bool = True,
) -> Document:
    """Clone a personal Document and its indexed pages/chunks/assets into a Study Group."""
    source_doc = session.scalar(
        select(Document)
        .options(
            selectinload(Document.subject),
            selectinload(Document.pages).selectinload(Page.chunks),
            selectinload(Document.pages).selectinload(Page.visual_assets),
            selectinload(Document.pages).selectinload(Page.tables),
        )
        .where(Document.id == source_document_id)
    )
    if source_doc is None:
        raise ValueError("Source document not found.")

    source_ws = (
        workspace_service.get_workspace(session, workspace_id=source_doc.workspace_id)
        if source_doc.workspace_id is not None
        else None
    )
    if (
        source_ws is None
        or source_ws.kind != "personal"
        or source_ws.owner_user_id != actor_user.id
    ):
        raise PermissionError("You can only share documents from your own Personal Workspace.")

    target_ws = workspace_service.get_workspace(session, workspace_id=target_group_id)
    if target_ws is None or target_ws.kind != "group" or not target_ws.is_active:
        raise ValueError("Target Study Group workspace not found.")

    workspace_service.reserve_upload_quota(
        session, target_ws.id, incoming_bytes=source_doc.file_size_bytes or 0
    )
    workspace_service.check_page_quota(
        session, target_ws.id, added_pages=source_doc.total_pages or 0
    )

    subj_code = (target_subject_code or source_doc.subject.code).strip().upper()
    subj_name = (target_subject_name or source_doc.subject.name).strip()
    target_subject = session.scalar(
        select(Subject).where(
            Subject.workspace_id == target_ws.id,
            Subject.code == subj_code,
        )
    )
    if target_subject is None:
        target_subject = Subject(
            workspace_id=target_ws.id,
            university=target_ws.name,
            code=subj_code,
            name=subj_name,
            term=source_doc.subject.term,
            description=source_doc.subject.description,
        )
        session.add(target_subject)
        session.flush()

    needs_approval = bool(getattr(target_ws, "require_publish_approval", False))
    effective_published = publish if (actor_role == "owner" or not needs_approval) else False

    new_doc_id = uuid.uuid4()
    ws_key = str(target_ws.id)
    new_src_key = document_source_key(
        str(target_subject.id),
        str(new_doc_id),
        source_doc.source_filename,
        workspace_id=ws_key,
    )
    if storage.exists(source_doc.source_storage_key):
        _copy_storage_object(storage, source_doc.source_storage_key, new_src_key)

    cloned_doc = Document(
        id=new_doc_id,
        workspace_id=target_ws.id,
        uploaded_by_user_id=actor_user.id,
        subject_id=target_subject.id,
        unit_id=None,
        version_group_id=new_doc_id,
        version_number=1,
        previous_version_id=None,
        doc_order=source_doc.doc_order,
        title=source_doc.title,
        doc_type=source_doc.doc_type,
        source_filename=source_doc.source_filename,
        source_mime_type=source_doc.source_mime_type,
        file_sha256=source_doc.file_sha256,
        file_size_bytes=source_doc.file_size_bytes,
        source_storage_key=new_src_key,
        total_pages=source_doc.total_pages,
        ingestion_status=source_doc.ingestion_status,
        ingestion_version=source_doc.ingestion_version,
        is_published=effective_published,
        metadata_json=dict(source_doc.metadata_json or {}),
    )
    session.add(cloned_doc)
    session.flush()
    workspace_service.release_upload_reservation(
        session,
        target_ws.id,
        reserved_bytes=source_doc.file_size_bytes or 0,
    )

    for page in source_doc.pages:
        new_page_img = None
        if page.rendered_image_key and storage.exists(page.rendered_image_key):
            ext = (
                page.rendered_image_key.rsplit(".", 1)[-1]
                if "." in page.rendered_image_key
                else "webp"
            )
            new_page_img = page_image_key(
                str(target_subject.id),
                str(new_doc_id),
                page.page_number,
                ext=ext,
                workspace_id=ws_key,
            )
            storage.save_bytes(new_page_img, storage.read_bytes(page.rendered_image_key))

        cloned_page = Page(
            id=uuid.uuid4(),
            document_id=new_doc_id,
            page_number=page.page_number,
            slide_title=page.slide_title,
            section_heading=page.section_heading,
            raw_text=page.raw_text,
            clean_markdown=page.clean_markdown,
            speaker_notes=page.speaker_notes,
            rendered_image_key=new_page_img,
            has_visuals=page.has_visuals,
            has_tables=page.has_tables,
            has_equations=page.has_equations,
            visual_complexity=page.visual_complexity,
            metadata_json=dict(page.metadata_json or {}),
        )
        session.add(cloned_page)
        session.flush()

        for chunk in page.chunks:
            session.add(
                Chunk(
                    id=uuid.uuid4(),
                    page_id=cloned_page.id,
                    document_id=new_doc_id,
                    subject_id=target_subject.id,
                    chunk_index=chunk.chunk_index,
                    chunk_type=chunk.chunk_type,
                    heading_path=chunk.heading_path,
                    content=chunk.content,
                    contextual_text=chunk.contextual_text,
                    bbox_json=dict(chunk.bbox_json) if chunk.bbox_json else None,
                    embedding=list(chunk.embedding) if chunk.embedding is not None else None,
                )
            )

        for asset in page.visual_assets:
            new_asset_key = asset.image_storage_key
            if asset.image_storage_key and storage.exists(asset.image_storage_key):
                ext = (
                    asset.image_storage_key.rsplit(".", 1)[-1]
                    if "." in asset.image_storage_key
                    else "png"
                )
                new_asset_key = asset_image_key(
                    str(target_subject.id),
                    str(new_doc_id),
                    page.page_number,
                    asset.asset_index,
                    ext=ext,
                    workspace_id=ws_key,
                )
                storage.save_bytes(new_asset_key, storage.read_bytes(asset.image_storage_key))
            session.add(
                VisualAsset(
                    id=uuid.uuid4(),
                    page_id=cloned_page.id,
                    document_id=new_doc_id,
                    subject_id=target_subject.id,
                    asset_index=asset.asset_index,
                    asset_type=asset.asset_type,
                    title=asset.title,
                    description=asset.description,
                    extracted_latex=asset.extracted_latex,
                    image_storage_key=new_asset_key,
                    bbox_json=dict(asset.bbox_json) if asset.bbox_json else None,
                    confidence=asset.confidence,
                    embedding=list(asset.embedding) if asset.embedding is not None else None,
                )
            )

        for table in page.tables:
            session.add(
                StructuredTable(
                    id=uuid.uuid4(),
                    page_id=cloned_page.id,
                    document_id=new_doc_id,
                    subject_id=target_subject.id,
                    table_index=table.table_index,
                    caption=table.caption,
                    headers_json=list(table.headers_json or []),
                    rows_json=[list(r) for r in (table.rows_json or [])],
                    markdown_table=table.markdown_table,
                    summary_text=table.summary_text,
                    embedding=list(table.embedding) if table.embedding is not None else None,
                )
            )

    session.flush()
    return cloned_doc


def _copy_storage_object(storage: StorageBackend, source_key: str, target_key: str) -> None:
    """Copy stored content through a bounded temporary file rather than a Python bytes value."""
    with tempfile.TemporaryDirectory(prefix="acadmess_share_copy_") as tmp_dir:
        staged = Path(tmp_dir) / "shared-object"
        storage.copy_to_path(source_key, staged)
        storage.save_file(target_key, staged)
