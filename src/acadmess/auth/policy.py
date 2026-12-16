"""Dynamic authorization policy resolving user enrollments into AccessScope."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.scope import AccessScope
from acadmess.config import Settings
from acadmess.db.models import Enrollment, SemesterCourse, Subject, User


class AccessDeniedError(PermissionError):
    """Raised when an authenticated user attempts to access unauthorized course material."""


class AccessPolicy:
    """Resolves a user's active course permissions directly from PostgreSQL."""

    @staticmethod
    def resolve_scope_for_user(session: Session, user_id: uuid.UUID) -> AccessScope:
        """Compute current AccessScope from ``users``, ``enrollments``, and ``semester_courses``."""
        user = session.scalar(select(User).where(User.id == user_id))
        if user is None or not user.is_active:
            raise AccessDeniedError("User account is missing or inactive.")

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
