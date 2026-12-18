"""Parent slide hydration, course outline assembly, and sibling slide navigation."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from acadmess.auth.policy import AccessDeniedError
from acadmess.auth.scope import AccessScope
from acadmess.db.models import CourseUnit, Document, Page, Subject
from acadmess.retrieval.models import (
    Citation,
    CourseOutline,
    OutlineDocument,
    OutlinePageSummary,
    OutlineUnit,
    PageContext,
    TableContext,
    VisualAssetContext,
)


def _page_to_context(
    page: Page,
    doc: Document,
    subj: Subject,
    unit: CourseUnit | None,
) -> PageContext:
    citation = Citation(
        subject_id=subj.id,
        subject_code=subj.code,
        subject_name=subj.name,
        unit_order=unit.unit_order if unit else None,
        unit_title=unit.title if unit else None,
        document_id=doc.id,
        document_title=doc.title,
        doc_type=doc.doc_type,
        doc_order=doc.doc_order,
        page_id=page.id,
        page_number=page.page_number,
        slide_title=page.slide_title,
    )
    tables = [
        TableContext(
            table_id=t.id,
            table_index=t.table_index,
            caption=t.caption,
            headers=t.headers_json,
            rows=t.rows_json,
            markdown_table=t.markdown_table,
        )
        for t in sorted(page.tables, key=lambda item: item.table_index)
    ]
    assets = [
        VisualAssetContext(
            asset_id=a.id,
            asset_index=a.asset_index,
            asset_type=a.asset_type,
            title=a.title,
            description=a.description,
            extracted_latex=a.extracted_latex,
            image_storage_key=a.image_storage_key,
            confidence=a.confidence,
        )
        for a in sorted(page.visual_assets, key=lambda item: item.asset_index)
    ]
    return PageContext(
        citation=citation,
        clean_markdown=page.clean_markdown or page.raw_text,
        speaker_notes=page.speaker_notes,
        rendered_image_key=page.rendered_image_key,
        has_visuals=bool(page.has_visuals),
        has_tables=bool(page.has_tables),
        has_equations=bool(page.has_equations),
        tables=tables,
        visual_assets=assets,
    )


class ContextService:
    """Provides ordered course outlines and parent-child slide/page hydration."""

    def get_course_outline(
        self,
        session: Session,
        *,
        subject_code: str | None = None,
        subject_id: uuid.UUID | None = None,
        scope: AccessScope | None = None,
    ) -> CourseOutline:
        stmt = select(Subject).options(
            selectinload(Subject.units),
            selectinload(Subject.documents).selectinload(Document.pages),
        )
        if subject_id is not None:
            stmt = stmt.where(Subject.id == subject_id)
        elif subject_code is not None:
            stmt = stmt.where(Subject.code == subject_code.strip().upper())
            if scope is not None and scope.university:
                stmt = stmt.where(Subject.university == scope.university)
            if scope is not None and not scope.is_admin:
                if not scope.allowed_subject_ids:
                    raise AccessDeniedError("No enrolled subjects accessible.")
                stmt = stmt.where(Subject.id.in_(scope.allowed_subject_ids))
        else:
            raise ValueError("Provide either subject_code or subject_id.")

        subj = session.scalar(stmt)
        if subj is None:
            if scope is not None and not scope.is_admin:
                raise AccessDeniedError("Subject not found or not accessible.")
            raise ValueError("Subject not found.")
        if scope is not None and not scope.allows_subject(subj.id):
            raise AccessDeniedError("Access denied to subject.")

        include_unpub = scope is None or scope.include_unpublished
        docs_by_unit: dict[uuid.UUID | None, list[OutlineDocument]] = {}
        for doc in sorted(subj.documents, key=lambda d: (d.doc_order, d.title)):
            if doc.ingestion_status != "ready":
                continue
            if scope is not None and not scope.allows_document(doc.id):
                continue
            if not include_unpub and not getattr(doc, "is_published", True):
                continue
            pages = [
                OutlinePageSummary(
                    page_id=p.id,
                    page_number=p.page_number,
                    slide_title=p.slide_title,
                    has_visuals=bool(p.has_visuals),
                    has_tables=bool(p.has_tables),
                    has_equations=bool(p.has_equations),
                )
                for p in sorted(doc.pages, key=lambda pg: pg.page_number)
            ]
            docs_by_unit.setdefault(doc.unit_id, []).append(
                OutlineDocument(
                    document_id=doc.id,
                    doc_order=doc.doc_order,
                    title=doc.title,
                    doc_type=doc.doc_type,
                    total_pages=doc.total_pages,
                    pages=pages,
                )
            )

        outline_units: list[OutlineUnit] = []
        for unit in sorted(subj.units, key=lambda u: u.unit_order):
            outline_units.append(
                OutlineUnit(
                    unit_id=unit.id,
                    unit_order=unit.unit_order,
                    title=unit.title,
                    summary=unit.summary,
                    documents=docs_by_unit.get(unit.id, []),
                )
            )

        unassigned = docs_by_unit.get(None, [])
        if unassigned:
            outline_units.append(
                OutlineUnit(
                    unit_id=None,
                    unit_order=0,
                    title="Unassigned Course Materials",
                    documents=unassigned,
                )
            )

        return CourseOutline(
            subject_id=subj.id,
            code=subj.code,
            name=subj.name,
            term=subj.term,
            description=subj.description,
            units=outline_units,
        )

    def get_slide_content(
        self,
        session: Session,
        *,
        document_id: uuid.UUID,
        start_page: int,
        end_page: int | None = None,
        max_pages: int = 8,
        scope: AccessScope | None = None,
    ) -> list[PageContext]:
        if start_page < 1:
            raise ValueError("start_page must be >= 1.")
        effective_end = start_page if end_page is None else max(start_page, end_page)
        capped_end = min(effective_end, start_page + max_pages - 1)

        doc = session.scalar(
            select(Document)
            .options(
                selectinload(Document.subject),
                selectinload(Document.unit),
            )
            .where(Document.id == document_id)
        )
        if doc is None:
            raise ValueError(f"Document {document_id} not found.")
        if scope is not None:
            if not scope.allows_subject(doc.subject_id) or not scope.allows_document(doc.id):
                raise AccessDeniedError("Access denied to document.")
            if not scope.include_unpublished and not getattr(doc, "is_published", True):
                raise AccessDeniedError("Document is not published.")

        pages = session.scalars(
            select(Page)
            .options(selectinload(Page.tables), selectinload(Page.visual_assets))
            .where(
                Page.document_id == document_id,
                Page.page_number >= start_page,
                Page.page_number <= capped_end,
            )
            .order_by(Page.page_number.asc())
        ).all()

        return [_page_to_context(p, doc, doc.subject, doc.unit) for p in pages]

    def get_related_slides(
        self,
        session: Session,
        *,
        page_id: uuid.UUID,
        window: int = 2,
        scope: AccessScope | None = None,
    ) -> list[PageContext]:
        target = session.scalar(select(Page).where(Page.id == page_id))
        if target is None:
            raise ValueError(f"Page {page_id} not found.")

        clamped_window = max(1, min(window, 5))
        start_page = max(1, target.page_number - clamped_window)
        end_page = target.page_number + clamped_window
        return self.get_slide_content(
            session,
            document_id=target.document_id,
            start_page=start_page,
            end_page=end_page,
            max_pages=clamped_window * 2 + 1,
            scope=scope,
        )
