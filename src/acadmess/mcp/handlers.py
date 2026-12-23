"""Read-only academic knowledge engine handlers backing MCP tools and resources."""

import io
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any, Literal

from PIL import Image as PILImage
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from acadmess.auth.policy import AccessDeniedError
from acadmess.auth.scope import AccessScope
from acadmess.db.models import (
    CourseUnit,
    Document,
    Page,
    QuickDocument,
    QuickPage,
    VisualAsset,
)
from acadmess.retrieval.context import ContextService
from acadmess.retrieval.models import PageContext
from acadmess.retrieval.search import RetrievalService
from acadmess.services.courses import CourseService
from acadmess.storage.base import StorageBackend


def _parse_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value.strip())
    except (ValueError, AttributeError):
        return None


def _convert_image_bytes(
    raw_bytes: bytes, source_ext: str, target_format: str
) -> tuple[bytes, str]:
    """Convert stored image bytes (e.g. webp) to target format (png or webp)."""
    src = source_ext.lower().lstrip(".")
    tgt = target_format.lower().lstrip(".")
    if src == tgt or (src == "jpg" and tgt == "jpeg"):
        mime = "image/jpeg" if src in {"jpg", "jpeg"} else f"image/{src}"
        return raw_bytes, mime

    with PILImage.open(io.BytesIO(raw_bytes)) as img:
        buf = io.BytesIO()
        if tgt == "png":
            img.save(buf, format="PNG", optimize=True)
            return buf.getvalue(), "image/png"
        if tgt == "webp":
            img.save(buf, format="WEBP", quality=85)
            return buf.getvalue(), "image/webp"
        img.convert("RGB").save(buf, format="JPEG", quality=88)
        return buf.getvalue(), "image/jpeg"


def _format_page_context(ctx: PageContext) -> dict[str, Any]:
    return {
        "page_id": str(ctx.citation.page_id),
        "document_id": str(ctx.citation.document_id),
        "document_title": ctx.citation.document_title,
        "doc_type": ctx.citation.doc_type,
        "subject_code": ctx.citation.subject_code,
        "subject_name": ctx.citation.subject_name,
        "unit_order": ctx.citation.unit_order,
        "unit_title": ctx.citation.unit_title,
        "page_number": ctx.citation.page_number,
        "slide_title": ctx.citation.slide_title,
        "clean_markdown": ctx.clean_markdown,
        "speaker_notes": ctx.speaker_notes,
        "has_rendered_image": ctx.rendered_image_key is not None,
        "has_visuals": ctx.has_visuals,
        "has_tables": ctx.has_tables,
        "has_equations": ctx.has_equations,
        "tables": [
            {
                "table_id": str(t.table_id),
                "table_index": t.table_index,
                "caption": t.caption,
                "headers": t.headers,
                "rows": t.rows,
                "markdown_table": t.markdown_table,
            }
            for t in ctx.tables
        ],
        "visual_assets": [
            {
                "asset_id": str(a.asset_id),
                "asset_index": a.asset_index,
                "asset_type": a.asset_type,
                "title": a.title,
                "description": a.description,
                "extracted_latex": a.extracted_latex,
                "confidence": a.confidence,
            }
            for a in ctx.visual_assets
        ],
    }


class AcademicToolHandler:
    """Executes read-only MCP tool calls against the academic knowledge engine."""

    def __init__(
        self,
        *,
        session_provider: Callable[[], AbstractContextManager[Session]],
        storage: StorageBackend,
        retrieval_service: RetrievalService,
        context_service: ContextService | None = None,
        course_service: CourseService | None = None,
        scope_resolver: Callable[[], AccessScope] | None = None,
    ) -> None:
        self.session_provider = session_provider
        self.storage = storage
        self.retrieval_service = retrieval_service
        self.context_service = context_service or ContextService()
        self.course_service = course_service or CourseService()
        self.scope_resolver = scope_resolver

    def _active_scope(self, scope: AccessScope | None) -> AccessScope:
        if scope is not None:
            return scope
        if self.scope_resolver is not None:
            return self.scope_resolver()
        return AccessScope.owner_unrestricted()

    def list_subjects(
        self, *, term: str | None = None, scope: AccessScope | None = None
    ) -> dict[str, Any]:
        active_scope = self._active_scope(scope)
        with self.session_provider() as session:
            subjects = self.course_service.list_subjects(
                session, term=term, scope=active_scope
            )
            doc_stmt = select(Document.subject_id, func.count(Document.id)).where(
                Document.ingestion_status == "ready"
            )
            if not active_scope.include_unpublished:
                doc_stmt = doc_stmt.where(Document.is_published.is_(True))
            doc_counts = dict(
                session.execute(doc_stmt.group_by(Document.subject_id)).all()
            )
            unit_counts = dict(
                session.execute(
                    select(CourseUnit.subject_id, func.count(CourseUnit.id)).group_by(
                        CourseUnit.subject_id
                    )
                ).all()
            )
            quick_stmt = select(func.count(QuickDocument.id)).where(
                QuickDocument.ingestion_status == "ready"
            )
            if active_scope.workspace_ids is not None:
                if active_scope.workspace_ids:
                    quick_stmt = quick_stmt.where(
                        QuickDocument.workspace_id.in_(active_scope.workspace_ids)
                    )
                else:
                    quick_stmt = quick_stmt.where(QuickDocument.id.is_(None))
            if not active_scope.include_unpublished:
                quick_stmt = quick_stmt.where(QuickDocument.is_published.is_(True))
            quick_count = int(session.scalar(quick_stmt) or 0)
            result: dict[str, Any] = {
                "subjects": [
                    {
                        "subject_id": str(s.id),
                        "workspace_id": (
                            str(s.workspace_id)
                            if getattr(s, "workspace_id", None) is not None
                            else None
                        ),
                        "university": s.university,
                        "code": s.code,
                        "name": s.name,
                        "term": s.term,
                        "description": s.description,
                        "aliases": s.aliases,
                        "unit_count": int(unit_counts.get(s.id, 0)),
                        "document_count": int(doc_counts.get(s.id, 0)),
                    }
                    for s in subjects
                ],
                "quick_document_count": quick_count,
            }
            if quick_count > 0:
                result["hint"] = (
                    f"{quick_count} standalone document(s) available in Quick Upload. "
                    "Call list_quick_documents() and read_quick_document() to read them."
                )
            return result

    def get_course_outline(
        self, *, subject: str, scope: AccessScope | None = None
    ) -> dict[str, Any]:
        active_scope = self._active_scope(scope)
        subj_uuid = _parse_uuid(subject)
        with self.session_provider() as session:
            outline = self.context_service.get_course_outline(
                session,
                subject_id=subj_uuid,
                subject_code=None if subj_uuid else subject,
                scope=active_scope,
            )
            return outline.model_dump(mode="json")

    def _find_matching_quick_docs(
        self,
        session: Session,
        *,
        query: str,
        scope: AccessScope,
        images_only: bool = False,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Lightweight keyword match over QuickDocument/QuickPage (no vector RAG)."""
        stmt = (
            select(QuickDocument)
            .options(selectinload(QuickDocument.pages))
            .where(QuickDocument.ingestion_status == "ready")
            .order_by(QuickDocument.created_at.desc())
        )
        if scope.workspace_ids is not None:
            if not scope.workspace_ids:
                return []
            stmt = stmt.where(QuickDocument.workspace_id.in_(scope.workspace_ids))
        if not scope.include_unpublished:
            stmt = stmt.where(QuickDocument.is_published.is_(True))

        docs = list(session.scalars(stmt).all())
        terms = [t.strip().lower() for t in query.split() if len(t.strip()) >= 2]
        matches: list[tuple[int, dict[str, Any]]] = []
        for d in docs:
            pages = sorted(d.pages, key=lambda p: p.page_number)
            if images_only and not any(p.rendered_image_key is not None for p in pages):
                continue
            title_blob = f"{d.title} {d.source_filename}".lower()
            title_score = sum(3 for t in terms if t in title_blob)
            matching_pages: list[int] = []
            for p in pages:
                if images_only and p.rendered_image_key is None:
                    continue
                p_blob = f"{p.label or ''} {p.clean_markdown or p.raw_text}".lower()
                if terms and any(t in p_blob for t in terms):
                    matching_pages.append(p.page_number)
            score = title_score + len(matching_pages)
            if score > 0 or not terms:
                matches.append(
                    (
                        score,
                        {
                            "document_id": str(d.id),
                            "title": d.title,
                            "source_filename": d.source_filename,
                            "file_type": d.file_ext.lstrip("."),
                            "total_pages": d.total_pages,
                            "matching_pages": matching_pages[:6],
                            "image_pages": [
                                p.page_number for p in pages if p.rendered_image_key is not None
                            ][:6],
                        },
                    )
                )
        matches.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in matches[:limit]]

    def search_course_materials(
        self,
        *,
        query: str,
        subject: str | None = None,
        unit_order: int | None = None,
        doc_type: str | None = None,
        chunk_types: list[str] | None = None,
        limit: int = 8,
        scope: AccessScope | None = None,
    ) -> dict[str, Any]:
        active_scope = self._active_scope(scope)
        subj_uuid = _parse_uuid(subject) if subject else None
        clamped_limit = max(1, min(limit, 15))
        with self.session_provider() as session:
            resp = self.retrieval_service.search_materials(
                session,
                query,
                subject_id=subj_uuid,
                subject_code=None if (subj_uuid or not subject) else subject,
                unit_order=unit_order,
                doc_type=doc_type,
                chunk_types=chunk_types,
                limit=clamped_limit,
                scope=active_scope,
            )
            payload = resp.model_dump(mode="json")
            if subject is None:
                quick_matches = self._find_matching_quick_docs(
                    session, query=query, scope=active_scope
                )
                if quick_matches:
                    payload["quick_documents"] = quick_matches
                    if not payload.get("hits"):
                        payload["guidance"] = (
                            "No course subject hits matched, but matching Quick Upload "
                            "document(s) were found. Call read_quick_document(document_id=...) "
                            "or get_quick_document_image(document_id=..., page_number=...) "
                            "to inspect them."
                        )
            return payload

    def search_visual_assets(
        self,
        *,
        query: str,
        subject: str | None = None,
        asset_types: list[str] | None = None,
        limit: int = 8,
        scope: AccessScope | None = None,
    ) -> dict[str, Any]:
        active_scope = self._active_scope(scope)
        subj_uuid = _parse_uuid(subject) if subject else None
        clamped_limit = max(1, min(limit, 15))
        with self.session_provider() as session:
            resp = self.retrieval_service.search_visual_assets(
                session,
                query,
                subject_id=subj_uuid,
                subject_code=None if (subj_uuid or not subject) else subject,
                asset_types=asset_types,
                limit=clamped_limit,
                scope=active_scope,
            )
            payload = resp.model_dump(mode="json")
            if subject is None:
                quick_visuals = self._find_matching_quick_docs(
                    session, query=query, scope=active_scope, images_only=True
                )
                if quick_visuals:
                    payload["quick_document_images"] = quick_visuals
            return payload

    def get_slide_content(
        self,
        *,
        document_id: str,
        page_number: int,
        end_page: int | None = None,
        scope: AccessScope | None = None,
    ) -> dict[str, Any]:
        active_scope = self._active_scope(scope)
        doc_uuid = uuid.UUID(document_id)
        with self.session_provider() as session:
            pages = self.context_service.get_slide_content(
                session,
                document_id=doc_uuid,
                start_page=page_number,
                end_page=end_page,
                max_pages=8,
                scope=active_scope,
            )
            return {
                "document_id": str(doc_uuid),
                "pages": [_format_page_context(p) for p in pages],
            }

    def get_related_slides(
        self,
        *,
        page_id: str,
        window: int = 2,
        scope: AccessScope | None = None,
    ) -> dict[str, Any]:
        active_scope = self._active_scope(scope)
        page_uuid = uuid.UUID(page_id)
        with self.session_provider() as session:
            pages = self.context_service.get_related_slides(
                session, page_id=page_uuid, window=window, scope=active_scope
            )
            return {
                "anchor_page_id": str(page_uuid),
                "pages": [_format_page_context(p) for p in pages],
            }

    def get_slide_image(
        self,
        *,
        page_id: str | None = None,
        asset_id: str | None = None,
        output_format: Literal["png", "webp"] = "webp",
        scope: AccessScope | None = None,
    ) -> tuple[dict[str, Any], bytes, str]:
        if not page_id and not asset_id:
            raise ValueError("Provide either page_id or asset_id.")

        active_scope = self._active_scope(scope)
        with self.session_provider() as session:
            if asset_id:
                asset_uuid = uuid.UUID(asset_id)
                asset = session.scalar(
                    select(VisualAsset)
                    .options(selectinload(VisualAsset.page).selectinload(Page.document))
                    .where(VisualAsset.id == asset_uuid)
                )
                if asset is None:
                    raise ValueError(f"VisualAsset {asset_id} not found.")
                doc = asset.page.document
                if (
                    not active_scope.allows_subject(doc.subject_id)
                    or not active_scope.allows_document(doc.id)
                ):
                    raise AccessDeniedError("Access denied to visual asset.")
                if not active_scope.include_unpublished and not getattr(
                    doc, "is_published", True
                ):
                    raise AccessDeniedError("Document is not published.")
                storage_key = asset.image_storage_key
                meta = {
                    "kind": "visual_asset",
                    "asset_id": str(asset.id),
                    "page_id": str(asset.page_id),
                    "document_id": str(asset.document_id),
                    "document_title": doc.title,
                    "page_number": asset.page.page_number,
                    "slide_title": asset.page.slide_title,
                    "asset_type": asset.asset_type,
                    "title": asset.title,
                    "description": asset.description,
                    "extracted_latex": asset.extracted_latex,
                }
            else:
                page_uuid = uuid.UUID(page_id or "")
                page = session.scalar(
                    select(Page)
                    .options(selectinload(Page.document).selectinload(Document.subject))
                    .where(Page.id == page_uuid)
                )
                if page is None:
                    raise ValueError(f"Page {page_id} not found.")
                doc = page.document
                if not active_scope.allows_subject(doc.subject_id):
                    raise AccessDeniedError("Access denied to slide image.")
                if not active_scope.include_unpublished and not getattr(
                    doc, "is_published", True
                ):
                    raise AccessDeniedError("Document is not published.")
                if not page.rendered_image_key:
                    raise ValueError(
                        f"Page {page_id} (page {page.page_number}) has no rendered slide image."
                    )
                storage_key = page.rendered_image_key
                meta = {
                    "kind": "slide_page",
                    "page_id": str(page.id),
                    "document_id": str(page.document_id),
                    "subject_code": doc.subject.code,
                    "document_title": doc.title,
                    "page_number": page.page_number,
                    "slide_title": page.slide_title,
                }

        raw_bytes = self.storage.read_bytes(storage_key)
        ext = storage_key.rsplit(".", 1)[-1] if "." in storage_key else "png"
        out_bytes, mime_type = _convert_image_bytes(raw_bytes, ext, output_format)
        return meta, out_bytes, mime_type

    def list_quick_documents(self, *, scope: AccessScope | None = None) -> dict[str, Any]:
        """List standalone Quick Upload documents (no-RAG direct read)."""
        active_scope = self._active_scope(scope)
        with self.session_provider() as session:
            stmt = (
                select(QuickDocument)
                .where(QuickDocument.ingestion_status == "ready")
                .order_by(QuickDocument.created_at.desc())
            )
            if active_scope.workspace_ids is not None:
                if not active_scope.workspace_ids:
                    return {"quick_documents": []}
                stmt = stmt.where(QuickDocument.workspace_id.in_(active_scope.workspace_ids))
            if not active_scope.include_unpublished:
                stmt = stmt.where(QuickDocument.is_published.is_(True))
            docs = list(session.scalars(stmt).all())
            return {
                "quick_documents": [
                    {
                        "document_id": str(d.id),
                        "title": d.title,
                        "source_filename": d.source_filename,
                        "file_type": d.file_ext.lstrip("."),
                        "total_pages": d.total_pages,
                        "created_at": d.created_at.isoformat() if d.created_at else None,
                    }
                    for d in docs
                ]
            }

    def read_quick_document(
        self,
        *,
        document_id: str,
        start_page: int = 1,
        end_page: int | None = None,
        query: str | None = None,
        scope: AccessScope | None = None,
    ) -> dict[str, Any]:
        """Read extracted pages/sections of a Quick Upload document directly without vector RAG."""
        active_scope = self._active_scope(scope)
        doc_uuid = uuid.UUID(document_id)
        with self.session_provider() as session:
            doc = session.scalar(
                select(QuickDocument)
                .options(selectinload(QuickDocument.pages))
                .where(QuickDocument.id == doc_uuid)
            )
            if doc is None:
                raise ValueError(f"Quick document {document_id} not found.")
            if (
                active_scope.workspace_ids is not None
                and doc.workspace_id not in active_scope.workspace_ids
            ):
                raise AccessDeniedError("Access denied to quick document.")
            if not active_scope.include_unpublished and not doc.is_published:
                raise AccessDeniedError("Quick document is not published.")

            pages = sorted(doc.pages, key=lambda p: p.page_number)
            q_norm = (query or "").strip().lower()
            if q_norm:
                matched = [
                    p
                    for p in pages
                    if q_norm in (p.clean_markdown or p.raw_text or "").lower()
                    or q_norm in (p.label or "").lower()
                ]
                return {
                    "document_id": str(doc.id),
                    "title": doc.title,
                    "file_type": doc.file_ext.lstrip("."),
                    "total_pages": doc.total_pages,
                    "query": query,
                    "pages": [
                        {
                            "page_number": p.page_number,
                            "label": p.label,
                            "clean_markdown": p.clean_markdown or p.raw_text,
                            "has_image": p.rendered_image_key is not None,
                            "assets": [
                                {
                                    "asset_index": a.get("asset_index"),
                                    "asset_type": a.get("asset_type"),
                                    "title": a.get("title"),
                                }
                                for a in (getattr(p, "metadata_json", None) or {}).get("assets", [])
                                if isinstance(a, dict)
                            ],
                        }
                        for p in matched[:12]
                    ],
                }

            start = max(1, start_page)
            stop = end_page if end_page is not None and end_page >= start else doc.total_pages
            selected: list[dict[str, Any]] = []
            char_budget = 16000
            used_chars = 0
            next_page: int | None = None
            for p in pages:
                if p.page_number < start or p.page_number > stop:
                    continue
                content = p.clean_markdown or p.raw_text or ""
                if selected and used_chars + len(content) > char_budget:
                    next_page = p.page_number
                    break
                selected.append(
                    {
                        "page_number": p.page_number,
                        "label": p.label,
                        "clean_markdown": content,
                        "has_image": p.rendered_image_key is not None,
                        "assets": [
                            {
                                "asset_index": a.get("asset_index"),
                                "asset_type": a.get("asset_type"),
                                "title": a.get("title"),
                            }
                            for a in (getattr(p, "metadata_json", None) or {}).get("assets", [])
                            if isinstance(a, dict)
                        ],
                    }
                )
                used_chars += len(content)

            return {
                "document_id": str(doc.id),
                "title": doc.title,
                "file_type": doc.file_ext.lstrip("."),
                "total_pages": doc.total_pages,
                "next_page": next_page,
                "pages": selected,
            }

    def get_quick_document_image(
        self,
        *,
        document_id: str,
        page_number: int = 1,
        asset_index: int | None = None,
        output_format: Literal["png", "webp"] = "webp",
        scope: AccessScope | None = None,
    ) -> tuple[dict[str, Any], bytes, str]:
        """Return a rendered page, extracted figure crop, or standalone image from Quick Upload."""
        active_scope = self._active_scope(scope)
        doc_uuid = uuid.UUID(document_id)
        with self.session_provider() as session:
            doc = session.scalar(
                select(QuickDocument).where(QuickDocument.id == doc_uuid)
            )
            if doc is None:
                raise ValueError(f"Quick document {document_id} not found.")
            if (
                active_scope.workspace_ids is not None
                and doc.workspace_id not in active_scope.workspace_ids
            ):
                raise AccessDeniedError("Access denied to quick document.")
            if not active_scope.include_unpublished and not doc.is_published:
                raise AccessDeniedError("Quick document is not published.")

            page = session.scalar(
                select(QuickPage).where(
                    QuickPage.quick_document_id == doc.id,
                    QuickPage.page_number == page_number,
                )
            )
            if page is None:
                raise ValueError(
                    f"Quick document {document_id} page {page_number} not found."
                )

            if asset_index is not None:
                assets = (page.metadata_json or {}).get("assets", [])
                match = next(
                    (
                        a
                        for a in assets
                        if isinstance(a, dict) and a.get("asset_index") == asset_index
                    ),
                    None,
                )
                if not match or not match.get("image_key"):
                    raise ValueError(
                        f"Quick document {document_id} page {page_number} "
                        f"asset {asset_index} not found."
                    )
                storage_key = str(match["image_key"])
            elif page.rendered_image_key:
                storage_key = page.rendered_image_key
            else:
                raise ValueError(
                    f"Quick document {document_id} page {page_number} has no stored image."
                )

            meta = {
                "kind": "quick_document_image",
                "document_id": str(doc.id),
                "title": doc.title,
                "page_number": page.page_number,
                "asset_index": asset_index,
                "label": page.label,
            }

        raw_bytes = self.storage.read_bytes(storage_key)
        ext = storage_key.rsplit(".", 1)[-1] if "." in storage_key else "png"
        out_bytes, mime_type = _convert_image_bytes(raw_bytes, ext, output_format)
        return meta, out_bytes, mime_type
