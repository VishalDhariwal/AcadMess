"""Dynamic authorization policy resolving memberships and enrollments into AccessScope."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.scope import AccessScope
from acadmess.config import Settings
from acadmess.db.models import (
    Document,
    Enrollment,
    SemesterCourse,
    StudyGroup,
    StudyGroupItem,
    StudyGroupMember,
    Subject,
    SubjectInstructor,
    User,
    Workspace,
    WorkspaceMembership,
)


class AccessDeniedError(PermissionError):
    """Raised when an authenticated user attempts to access unauthorized course material."""


class AccessPolicy:
    """Resolves a user's active permissions across workspaces and courses from PostgreSQL."""

    @staticmethod
    def _resolve_membership_subjects(
        session: Session,
        user: User,
        ws: Workspace,
        mem: WorkspaceMembership,
    ) -> set[uuid.UUID]:
        if not ws.is_active or mem.status != "active":
            return set()

        if ws.kind == "personal":
            if mem.role in {"owner", "admin"}:
                return set(
                    session.scalars(
                        select(Subject.id).where(Subject.workspace_id == ws.id)
                    ).all()
                )
            return set()

        if ws.kind == "group":
            if mem.role in {"owner", "contributor"}:
                return set(
                    session.scalars(
                        select(Subject.id).where(Subject.workspace_id == ws.id)
                    ).all()
                )
            return set()

        # University workspace roles
        if mem.role == "admin":
            return set(
                session.scalars(
                    select(Subject.id).where(Subject.workspace_id == ws.id)
                ).all()
            )

        if mem.role == "teacher":
            return set(
                session.scalars(
                    select(Subject.id)
                    .join(SubjectInstructor, SubjectInstructor.subject_id == Subject.id)
                    .where(
                        Subject.workspace_id == ws.id,
                        SubjectInstructor.user_id == user.id,
                    )
                ).all()
            )

        # Student role in university workspace: active enrollment + current semester curriculum
        rows = session.execute(
            select(Enrollment, Subject)
            .join(Subject, Enrollment.subject_id == Subject.id)
            .where(
                Enrollment.user_id == user.id,
                Enrollment.status == "active",
            )
        ).all()
        ws_subjects = [
            subj
            for _enr, subj in rows
            if (subj.workspace_id == ws.id)
            or (subj.workspace_id is None and subj.university == ws.name)
        ]
        if not ws_subjects:
            return set()

        subject_ids = [s.id for s in ws_subjects]
        offerings = list(
            session.scalars(
                select(SemesterCourse).where(SemesterCourse.subject_id.in_(subject_ids))
            ).all()
        )
        offerings_by_subj: dict[uuid.UUID, list[SemesterCourse]] = {}
        for off in offerings:
            offerings_by_subj.setdefault(off.subject_id, []).append(off)

        target_sem = (
            mem.current_semester
            if mem.current_semester is not None
            else user.current_semester
        )
        target_prog = mem.program or user.program

        allowed: set[uuid.UUID] = set()
        for subj in ws_subjects:
            subj_offerings = offerings_by_subj.get(subj.id, [])
            if subj_offerings and target_sem is not None:
                matching = [
                    off
                    for off in subj_offerings
                    if off.semester == target_sem
                    and (
                        off.workspace_id == ws.id
                        or (off.workspace_id is None and off.university == ws.name)
                    )
                    and (not target_prog or off.program == target_prog)
                ]
                if not matching:
                    continue
            allowed.add(subj.id)
        return allowed

    @staticmethod
    def _build_workspace_scope(
        session: Session,
        user: User,
        pairs: list[tuple[WorkspaceMembership, Workspace]],
    ) -> AccessScope:
        allowed_ws: set[uuid.UUID] = set()
        allowed_subjects: set[uuid.UUID] = set()
        for mem, ws in pairs:
            allowed_ws.add(ws.id)
            allowed_subjects.update(
                AccessPolicy._resolve_membership_subjects(session, user, ws, mem)
            )

        allowed_docs: set[uuid.UUID] | None = None
        if any(ws.kind == "personal" for _m, ws in pairs):
            group_items = list(
                session.scalars(
                    select(StudyGroupItem)
                    .join(StudyGroupMember, StudyGroupMember.group_id == StudyGroupItem.group_id)
                    .join(StudyGroup, StudyGroup.id == StudyGroupItem.group_id)
                    .where(
                        StudyGroupMember.user_id == user.id,
                        StudyGroup.is_active.is_(True),
                        StudyGroupItem.is_approved.is_(True),
                    )
                ).all()
            )
            if group_items:
                own_doc_ids = set(
                    session.scalars(
                        select(Document.id).where(
                            Document.subject_id.in_(allowed_subjects),
                            Document.ingestion_status == "ready",
                        )
                    ).all()
                ) if allowed_subjects else set()
                allowed_docs = own_doc_ids | {it.document_id for it in group_items}
                allowed_subjects.update(it.subject_id for it in group_items)

        uni_label = (
            pairs[0][1].name
            if len(pairs) == 1 and pairs[0][1].kind == "university"
            else None
        )
        return AccessScope.student(
            user_id=user.id,
            university=uni_label,
            program=pairs[0][0].program if len(pairs) == 1 else None,
            semester=pairs[0][0].current_semester if len(pairs) == 1 else None,
            allowed_subject_ids=allowed_subjects,
            workspace_ids=allowed_ws,
            allowed_document_ids=allowed_docs,
        )

    @staticmethod
    def resolve_scope_for_user(
        session: Session,
        user_id: uuid.UUID,
        *,
        workspace_ids: list[uuid.UUID] | set[uuid.UUID] | None = None,
    ) -> AccessScope:
        """Compute current AccessScope from workspace memberships and enrollments."""
        user = session.scalar(select(User).where(User.id == user_id))
        if user is None or not user.is_active:
            raise AccessDeniedError("User account is missing or inactive.")

        raw_mem_rows = session.execute(
            select(WorkspaceMembership, Workspace)
            .join(Workspace, WorkspaceMembership.workspace_id == Workspace.id)
            .where(
                WorkspaceMembership.user_id == user.id,
                WorkspaceMembership.status == "active",
                Workspace.is_active.is_(True),
            )
        ).all()
        mem_rows = [
            (m, w)
            for m, w in raw_mem_rows
            if isinstance(m, WorkspaceMembership) and isinstance(w, Workspace)
        ]

        if workspace_ids is not None:
            ws_filter = set(workspace_ids)
            filtered = [(mem, ws) for mem, ws in mem_rows if ws.id in ws_filter]
            return AccessPolicy._build_workspace_scope(session, user, list(filtered))

        if mem_rows:
            return AccessPolicy._build_workspace_scope(session, user, list(mem_rows))

        # Backward-compatible legacy fallback when no WorkspaceMembership rows exist.
        if user.role == "admin":
            return AccessScope(
                is_admin=True,
                user_id=user.id,
                university=user.university,
                program=user.program,
                semester=user.current_semester,
                allowed_subject_ids=None,
                include_unpublished=True,
            )

        rows = session.execute(
            select(Enrollment, Subject)
            .join(Subject, Enrollment.subject_id == Subject.id)
            .where(
                Enrollment.user_id == user.id,
                Enrollment.status == "active",
            )
        ).all()

        if not rows:
            return AccessScope.student(
                user_id=user.id,
                university=user.university,
                program=user.program,
                semester=user.current_semester,
                allowed_subject_ids=set(),
            )

        subject_ids = [subj.id for _enr, subj in rows]
        offerings = list(
            session.scalars(
                select(SemesterCourse).where(SemesterCourse.subject_id.in_(subject_ids))
            ).all()
        )
        offerings_by_subj: dict[uuid.UUID, list[SemesterCourse]] = {}
        for off in offerings:
            offerings_by_subj.setdefault(off.subject_id, []).append(off)

        allowed: set[uuid.UUID] = set()
        for _enr, subj in rows:
            if user.university and subj.university != user.university:
                continue

            subj_offerings = offerings_by_subj.get(subj.id, [])
            if subj_offerings and user.current_semester is not None:
                matching = [
                    off
                    for off in subj_offerings
                    if off.semester == user.current_semester
                    and (not user.university or off.university == user.university)
                    and (not user.program or off.program == user.program)
                ]
                if not matching:
                    continue

            allowed.add(subj.id)

        return AccessScope.student(
            user_id=user.id,
            university=user.university,
            program=user.program,
            semester=user.current_semester,
            allowed_subject_ids=allowed,
        )

    @staticmethod
    def resolve_scope_for_email(session: Session, email: str) -> AccessScope:
        """Resolve AccessScope by user email (used by scoped STDIO mode)."""
        user = session.scalar(select(User).where(User.email == email.strip().lower()))
        if user is None:
            raise AccessDeniedError(f"User {email!r} not found.")
        return AccessPolicy.resolve_scope_for_user(session, user.id)

    @staticmethod
    def validate_stdio_access(settings: Settings, *, user_email: str | None) -> None:
        """Fail closed unless STDIO has an explicit user email or explicit owner opt-in."""
        if user_email:
            return
        if settings.stdio_owner_mode and settings.env_mode != "production":
            return
        raise AccessDeniedError(
            "STDIO MCP server requires either --user-email <email> or explicit "
            "ACADMESS_STDIO_OWNER_MODE=true (dev mode only)."
        )
