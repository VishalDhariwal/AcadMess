"""Personal-workspace authorization policy resolving AccessScope from PostgreSQL."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.scope import AccessScope
from acadmess.config import Settings
from acadmess.db.models import Subject, User, Workspace, WorkspaceMembership


class AccessDeniedError(PermissionError):
    """Raised when an authenticated user attempts to access unauthorized material."""


class AccessPolicy:
    """Resolves a user's active permissions across personal workspaces."""

    @staticmethod
    def _resolve_membership_subjects(
        session: Session,
        _user: User,
        ws: Workspace,
        mem: WorkspaceMembership,
    ) -> set[uuid.UUID]:
        if not ws.is_active or mem.status != "active":
            return set()
        if mem.role in {"owner", "admin"}:
            return set(
                session.scalars(select(Subject.id).where(Subject.workspace_id == ws.id)).all()
            )
        return set()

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
        return AccessScope.student(
            user_id=user.id,
            university=None,
            program=None,
            semester=None,
            allowed_subject_ids=allowed_subjects,
            workspace_ids=allowed_ws,
            allowed_document_ids=None,
        )

    @staticmethod
    def resolve_scope_for_user(
        session: Session,
        user_id: uuid.UUID,
        *,
        workspace_ids: list[uuid.UUID] | set[uuid.UUID] | None = None,
    ) -> AccessScope:
        """Compute current AccessScope from personal workspace memberships."""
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

        if user.role == "admin":
            return AccessScope(
                is_admin=True,
                user_id=user.id,
                allowed_subject_ids=None,
                include_unpublished=True,
            )

        return AccessScope.student(
            user_id=user.id,
            allowed_subject_ids=set(),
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
