"""Shared data loader for Acadmess SaaS portal pages."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalContext
from acadmess.api.ui.components import esc
from acadmess.db.models import (
    CourseUnit,
    Document,
    SemesterCourse,
    Subject,
    SubjectInstructor,
    User,
    WorkspaceInviteCode,
    WorkspaceMembership,
)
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
    """Scoped subjects, units, documents, curriculum, quota, and admin lists."""

    subjects: list[Subject] = field(default_factory=list)
    units: list[CourseUnit] = field(default_factory=list)
    offerings: list[SemesterCourse] = field(default_factory=list)
    docs: list[Document] = field(default_factory=list)
    quota: QuotaUsage | None = None
    members: list[tuple[WorkspaceMembership, User]] = field(default_factory=list)
    instructors: list[tuple[SubjectInstructor, Subject, User]] = field(default_factory=list)
    invites: list[WorkspaceInviteCode] = field(default_factory=list)

    units_by_subj: dict[uuid.UUID, list[CourseUnit]] = field(default_factory=dict)
    docs_by_subj: dict[uuid.UUID, list[Document]] = field(default_factory=dict)
    offerings_by_subj: dict[uuid.UUID, list[SemesterCourse]] = field(default_factory=dict)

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
    """Fetch workspace- and role-scoped records for rendering a portal page."""
    container = ctx.container
    active_ws = ctx.active_workspace
    is_personal = active_ws is not None and active_ws.kind == "personal"
    show_uni_admin = (
        active_ws is not None and active_ws.kind == "university" and ctx.role == "admin"
    )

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

        if not is_personal:
            off_stmt = (
                select(SemesterCourse)
                .options(selectinload(SemesterCourse.subject))
                .order_by(
                    SemesterCourse.university,
                    SemesterCourse.program,
                    SemesterCourse.semester,
                )
            )
            if active_ws is not None:
                off_stmt = off_stmt.where(SemesterCourse.workspace_id == active_ws.id)
            offerings = list(session.scalars(off_stmt).all())
            if ctx.allowed_subject_ids is not None:
                offerings = [o for o in offerings if o.subject_id in ctx.allowed_subject_ids]
            snap.offerings = offerings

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

        if active_ws is not None and active_ws.kind == "group":
            snap.members = list(
                session.execute(
                    select(WorkspaceMembership, User)
                    .join(User, WorkspaceMembership.user_id == User.id)
                    .where(WorkspaceMembership.workspace_id == active_ws.id)
                    .order_by(WorkspaceMembership.role, User.email)
                ).all()
            )

        if include_uni_admin_lists and show_uni_admin and active_ws is not None:
            snap.members = list(
                session.execute(
                    select(WorkspaceMembership, User)
                    .join(User, WorkspaceMembership.user_id == User.id)
                    .where(WorkspaceMembership.workspace_id == active_ws.id)
                    .order_by(WorkspaceMembership.role, User.email)
                ).all()
            )
            snap.instructors = list(
                session.execute(
                    select(SubjectInstructor, Subject, User)
                    .join(Subject, SubjectInstructor.subject_id == Subject.id)
                    .join(User, SubjectInstructor.user_id == User.id)
                    .where(Subject.workspace_id == active_ws.id)
                    .order_by(Subject.code, User.email)
                ).all()
            )
            snap.invites = list(
                session.scalars(
                    select(WorkspaceInviteCode)
                    .where(WorkspaceInviteCode.workspace_id == active_ws.id)
                    .order_by(WorkspaceInviteCode.created_at.desc())
                ).all()
            )

        for u in snap.units:
            snap.units_by_subj.setdefault(u.subject_id, []).append(u)
        for d in snap.docs:
            snap.docs_by_subj.setdefault(d.subject_id, []).append(d)
        for o in snap.offerings:
            snap.offerings_by_subj.setdefault(o.subject_id, []).append(o)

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
