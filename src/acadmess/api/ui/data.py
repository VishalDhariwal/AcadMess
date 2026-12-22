"""Shared data loader for Acadmess portal pages."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalContext
from acadmess.api.ui.components import esc
from acadmess.db.models import CourseUnit, Document, Subject
from acadmess.services.workspaces import QuotaUsage


def is_doc_published(doc: Document) -> bool:
    raw = getattr(doc, "is_published", None)
    ingestion_status = getattr(doc, "ingestion_status", "ready")
    return ingestion_status in {"ready", "completed"} and (True if raw is None else bool(raw))


def doc_processing_label(doc: Document) -> str | None:
    """Return a lifecycle label while ingestion is queued, running, or failed."""
    status = getattr(doc, "ingestion_status", "ready")
    if status in {"queued", "pending"}:
        return "Queued"
    if status in {"processing", "running"}:
        return "Processing"
    if status == "failed":
        return "Failed"
    return None


def doc_version_num(doc: Document) -> int:
    raw = getattr(doc, "version_number", None)
    return 1 if raw is None else int(raw)


@dataclass
class PortalSnapshot:
    """Scoped subjects, units, documents, and quota usage."""

    subjects: list[Subject] = field(default_factory=list)
    units: list[CourseUnit] = field(default_factory=list)
    docs: list[Document] = field(default_factory=list)
    quota: QuotaUsage | None = None

    units_by_subj: dict[uuid.UUID, list[CourseUnit]] = field(default_factory=dict)
    docs_by_subj: dict[uuid.UUID, list[Document]] = field(default_factory=dict)

    published_count: int = 0
    draft_count: int = 0
    subject_options_html: str = ""
    units_map: dict[str, list[dict[str, object]]] = field(default_factory=dict)
    doc_versions: list[dict[str, str]] = field(default_factory=list)
    default_uni: str = "Default"
    uni_readonly: bool = False


def load_portal_snapshot(
    ctx: PortalContext,
    *,
    include_uni_admin_lists: bool = False,
) -> PortalSnapshot:
    """Fetch workspace-scoped records for rendering a portal page."""
    _ = include_uni_admin_lists
    container = ctx.container
    active_ws = ctx.active_workspace

    snap = PortalSnapshot(
        default_uni=active_ws.name if active_ws is not None else "Default",
        uni_readonly=active_ws is not None,
    )

    with container.session_provider() as session:
        subjects = container.course_service.list_subjects(
            session, workspace_id=ctx.active_workspace_id
        )
        if ctx.allowed_subject_ids is not None:
            subjects = [s for s in subjects if s.id in ctx.allowed_subject_ids]
        snap.subjects = subjects
        subj_ids = {s.id for s in subjects}

        unit_stmt = select(CourseUnit).order_by(CourseUnit.subject_id, CourseUnit.unit_order)
        if active_ws is not None:
            snap.units = (
                list(session.scalars(unit_stmt.where(CourseUnit.subject_id.in_(subj_ids))).all())
                if subj_ids
                else []
            )
        else:
            snap.units = list(session.scalars(unit_stmt).all())

        doc_stmt = (
            select(Document)
            .options(selectinload(Document.subject), selectinload(Document.unit))
            .order_by(Document.created_at.desc(), Document.version_number.desc())
        )
        if active_ws is not None:
            if subj_ids:
                doc_stmt = doc_stmt.where(
                    Document.workspace_id == active_ws.id,
                    Document.subject_id.in_(subj_ids),
                )
                if not ctx.include_unpublished:
                    doc_stmt = doc_stmt.where(Document.is_published.is_(True))
                snap.docs = list(session.scalars(doc_stmt).all())
        else:
            snap.docs = list(session.scalars(doc_stmt).all())

        if active_ws is not None:
            snap.quota = container.workspace_service.get_quota_usage(session, active_ws.id)

        for u in snap.units:
            snap.units_by_subj.setdefault(u.subject_id, []).append(u)
        for d in snap.docs:
            snap.docs_by_subj.setdefault(d.subject_id, []).append(d)

        snap.published_count = sum(1 for d in snap.docs if is_doc_published(d))
        snap.draft_count = len(snap.docs) - snap.published_count
        snap.subject_options_html = "".join(
            f'<option value="{esc(s.code)}" data-uni="{esc(s.university)}" '
            f'data-sid="{s.id}">{esc(s.code)} — {esc(s.name)}</option>'
            for s in snap.subjects
        )
        snap.units_map = {
            f"{s.university}::{s.code}": [
                {"unit_order": u.unit_order, "title": u.title}
                for u in snap.units_by_subj.get(s.id, [])
            ]
            for s in snap.subjects
        }
        snap.doc_versions = [
            {
                "id": str(d.id),
                "subject_code": d.subject.code,
                "university": d.subject.university,
                "label": (
                    f"[{d.subject.code}] {d.title} "
                    f"(v{doc_version_num(d)} - {'Published' if is_doc_published(d) else 'Draft'})"
                ),
            }
            for d in snap.docs
        ]

    return snap
