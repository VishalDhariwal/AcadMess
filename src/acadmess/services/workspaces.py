"""Workspace, membership, teacher assignment, student invite code, and quota services."""

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from acadmess.config import Settings, get_settings
from acadmess.db.models import (
    Document,
    Subject,
    SubjectInstructor,
    User,
    Workspace,
    WorkspaceInviteCode,
    WorkspaceMembership,
)
from acadmess.services.users import UserService

VALID_WORKSPACE_ROLES = {"owner", "admin", "teacher", "student"}
VALID_WORKSPACE_KINDS = {"personal", "university"}


class QuotaExceededError(ValueError):
    """Raised when an upload or ingestion exceeds workspace quota or size limits."""


@dataclass(frozen=True)
class QuotaUsage:
    """Current storage, document, and page usage vs workspace limits."""

    used_bytes: int
    used_documents: int
    used_pages: int
    max_storage_bytes: int
    max_documents: int
    max_pages: int

    @property
    def remaining_bytes(self) -> int:
        return max(0, self.max_storage_bytes - self.used_bytes)

    @property
    def used_mb(self) -> float:
        return round(self.used_bytes / (1024 * 1024), 2)

    @property
    def max_mb(self) -> float:
        return round(self.max_storage_bytes / (1024 * 1024), 2)

    @property
    def percent_used(self) -> int:
        if self.max_storage_bytes <= 0:
            return 100
        return min(100, int((self.used_bytes * 100) / self.max_storage_bytes))


def slugify_workspace_name(name: str) -> str:
    """Convert an arbitrary workspace name into a URL-safe lowercase slug."""
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return (base or "workspace")[:110]


class WorkspaceService:
    """Manages personal and university workspaces, memberships, invite codes, and quotas."""

    def __init__(self, user_service: UserService | None = None) -> None:
        self.user_service = user_service or UserService()

    def _unique_slug(self, session: Session, raw: str) -> str:
        base = slugify_workspace_name(raw)
        candidate = base
        suffix = 2
        while session.scalar(select(Workspace).where(Workspace.slug == candidate)) is not None:
            candidate = f"{base[:100]}-{suffix}"
            suffix += 1
        return candidate

    def create_workspace(
        self,
        session: Session,
        *,
        name: str,
        kind: str = "personal",
        slug: str | None = None,
        owner_user_id: uuid.UUID | None = None,
        settings: Settings | None = None,
    ) -> Workspace:
        if kind not in VALID_WORKSPACE_KINDS:
            raise ValueError(f"Unsupported workspace kind {kind!r}.")
        cfg = settings or get_settings()
        ws_slug = self._unique_slug(session, slug or name)

        if kind == "personal":
            max_bytes = cfg.default_personal_max_storage_bytes
            max_docs = cfg.default_personal_max_documents
            max_pages = cfg.default_personal_max_pages
        else:
            max_bytes = cfg.default_university_max_storage_bytes
            max_docs = cfg.default_university_max_documents
            max_pages = cfg.default_university_max_pages

        ws = Workspace(
            slug=ws_slug,
            name=name.strip(),
            kind=kind,
            owner_user_id=owner_user_id,
            max_storage_bytes=max_bytes,
            max_documents=max_docs,
            max_pages=max_pages,
            is_active=True,
        )
        session.add(ws)
        session.flush()
        return ws

    def get_workspace(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID | None = None,
        slug: str | None = None,
        name: str | None = None,
    ) -> Workspace | None:
        if workspace_id is not None:
            return session.scalar(select(Workspace).where(Workspace.id == workspace_id))
        if slug is not None:
            return session.scalar(select(Workspace).where(Workspace.slug == slug.strip().lower()))
        if name is not None:
            return session.scalar(select(Workspace).where(Workspace.name == name.strip()))
        return None

    def list_workspaces(
        self, session: Session, *, kind: str | None = None
    ) -> list[Workspace]:
        stmt = select(Workspace).order_by(Workspace.kind, Workspace.name)
        if kind:
            stmt = stmt.where(Workspace.kind == kind)
        return list(session.scalars(stmt).all())

    def ensure_personal_workspace(
        self,
        session: Session,
        user: User,
        *,
        settings: Settings | None = None,
    ) -> Workspace:
        """Return the user's private personal workspace, creating it if missing."""
        existing = session.scalar(
            select(Workspace).where(
                Workspace.kind == "personal",
                Workspace.owner_user_id == user.id,
            )
        )
        if existing is not None:
            return existing

        label = f"{user.full_name.strip() or user.email.split('@')[0]}'s Workspace"
        slug_seed = f"personal-{user.email.split('@')[0]}"
        ws = self.create_workspace(
            session,
            name=label,
            kind="personal",
            slug=slug_seed,
            owner_user_id=user.id,
            settings=settings,
        )
        self.assign_member(
            session,
            workspace_id=ws.id,
            user_id=user.id,
            role="owner",
            status="active",
        )
        return ws

    def assign_member(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str,
        program: str | None = None,
        current_semester: int | None = None,
        status: str = "active",
    ) -> WorkspaceMembership:
        """Create or update a user's role in a workspace (admin-controlled)."""
        if role not in VALID_WORKSPACE_ROLES:
            raise ValueError(f"Invalid workspace role {role!r}.")
        if current_semester is not None and not (1 <= current_semester <= 8):
            raise ValueError("current_semester must be between 1 and 8.")

        membership = session.scalar(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )
        if membership is None:
            membership = WorkspaceMembership(
                workspace_id=workspace_id,
                user_id=user_id,
                role=role,
                program=program.strip() if program else None,
                current_semester=current_semester,
                status=status,
            )
            session.add(membership)
        else:
            membership.role = role
            if program is not None:
                membership.program = program.strip() if program else None
            if current_semester is not None:
                membership.current_semester = current_semester
            membership.status = status
        session.flush()
        return membership

    def list_user_workspaces(
        self, session: Session, user_id: uuid.UUID, *, active_only: bool = True
    ) -> list[tuple[Workspace, WorkspaceMembership]]:
        stmt = (
            select(Workspace, WorkspaceMembership)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(WorkspaceMembership.user_id == user_id)
            .order_by(Workspace.kind, Workspace.name)
        )
        if active_only:
            stmt = stmt.where(
                Workspace.is_active.is_(True),
                WorkspaceMembership.status == "active",
            )
        if not hasattr(session, "execute"):
            return []
        res = session.execute(stmt)
        if res is None:
            return []
        return [(ws, mem) for ws, mem in res.all()]

    def assign_subject_instructor(
        self,
        session: Session,
        *,
        subject_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SubjectInstructor:
        """Assign an approved teacher/admin/owner in the workspace to teach a subject."""
        subj = session.scalar(select(Subject).where(Subject.id == subject_id))
        if subj is None:
            raise ValueError(f"Subject {subject_id} not found.")
        if subj.workspace_id is not None:
            membership = session.scalar(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == subj.workspace_id,
                    WorkspaceMembership.user_id == user_id,
                    WorkspaceMembership.status == "active",
                )
            )
            if membership is None or membership.role not in {"owner", "admin", "teacher"}:
                raise ValueError(
                    "User must be an approved teacher or admin in this workspace before assignment."
                )

        existing = session.scalar(
            select(SubjectInstructor).where(
                SubjectInstructor.subject_id == subject_id,
                SubjectInstructor.user_id == user_id,
            )
        )
        if existing is not None:
            return existing
        row = SubjectInstructor(subject_id=subject_id, user_id=user_id)
        session.add(row)
        session.flush()
        return row

    def create_student_invite_code(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        program: str,
        semester: int,
        created_by_user_id: uuid.UUID | None = None,
        code: str | None = None,
        max_uses: int | None = None,
        expires_in_days: int | None = 30,
    ) -> WorkspaceInviteCode:
        """Create an admin-issued student invite code bound to (workspace, program, semester)."""
        if not (1 <= semester <= 8):
            raise ValueError("semester must be between 1 and 8.")
        ws = self.get_workspace(session, workspace_id=workspace_id)
        if ws is None or ws.kind != "university":
            raise ValueError("Invite codes can only be created for university workspaces.")

        raw_code = (
            code.strip().upper()
            if code
            else f"{ws.slug[:6].upper()}-S{semester}-{secrets.token_hex(3).upper()}"
        )
        expires_at = (
            datetime.now(UTC) + timedelta(days=expires_in_days)
            if expires_in_days is not None
            else None
        )
        invite = WorkspaceInviteCode(
            workspace_id=ws.id,
            code=raw_code,
            role="student",
            program=program.strip(),
            semester=semester,
            max_uses=max_uses,
            used_count=0,
            expires_at=expires_at,
            is_active=True,
            created_by_user_id=created_by_user_id,
        )
        session.add(invite)
        session.flush()
        return invite

    def redeem_student_invite_code(
        self,
        session: Session,
        *,
        code: str,
        user: User,
        elective_subject_ids: list[uuid.UUID] | None = None,
    ) -> WorkspaceMembership:
        """Validate a student invite code, join the university workspace, and sync enrollments."""
        cleaned = code.strip().upper()
        invite = session.scalar(
            select(WorkspaceInviteCode).where(WorkspaceInviteCode.code == cleaned)
        )
        if invite is None or not invite.is_active:
            raise ValueError("Invite code is invalid or inactive.")
        if invite.role != "student":
            raise ValueError("Invite code is only valid for student enrollment.")
        now = datetime.now(UTC)
        if invite.expires_at is not None:
            exp = (
                invite.expires_at.replace(tzinfo=UTC)
                if invite.expires_at.tzinfo is None
                else invite.expires_at
            )
            if exp <= now:
                raise ValueError("Invite code has expired.")
        if invite.max_uses is not None and invite.used_count >= invite.max_uses:
            raise ValueError("Invite code has reached its maximum usage limit.")

        ws = self.get_workspace(session, workspace_id=invite.workspace_id)
        if ws is None or not ws.is_active:
            raise ValueError("Target university workspace is inactive.")

        invite.used_count += 1
        membership = self.assign_member(
            session,
            workspace_id=ws.id,
            user_id=user.id,
            role="student",
            program=invite.program,
            current_semester=invite.semester,
            status="active",
        )
        self.user_service.sync_testing_enrollments(
            session,
            user=user,
            university=ws.name,
            program=invite.program,
            semester=invite.semester,
            elective_subject_ids=elective_subject_ids,
        )
        return membership

    def get_quota_usage(self, session: Session, workspace_id: uuid.UUID) -> QuotaUsage:
        ws = self.get_workspace(session, workspace_id=workspace_id)
        if ws is None:
            raise ValueError(f"Workspace {workspace_id} not found.")

        row = session.execute(
            select(
                func.coalesce(func.sum(Document.file_size_bytes), 0),
                func.count(Document.id),
                func.coalesce(func.sum(Document.total_pages), 0),
            ).where(Document.workspace_id == workspace_id)
        ).one()
        cfg = get_settings()
        default_bytes = (
            cfg.default_personal_max_storage_bytes
            if ws.kind == "personal"
            else cfg.default_university_max_storage_bytes
        )
        default_docs = (
            cfg.default_personal_max_documents
            if ws.kind == "personal"
            else cfg.default_university_max_documents
        )
        default_pages = (
            cfg.default_personal_max_pages
            if ws.kind == "personal"
            else cfg.default_university_max_pages
        )
        return QuotaUsage(
            used_bytes=int(row[0] or 0),
            used_documents=int(row[1] or 0),
            used_pages=int(row[2] or 0),
            max_storage_bytes=int(
                default_bytes if ws.max_storage_bytes is None else ws.max_storage_bytes
            ),
            max_documents=int(default_docs if ws.max_documents is None else ws.max_documents),
            max_pages=int(default_pages if ws.max_pages is None else ws.max_pages),
        )

    def check_upload_quota(
        self,
        session: Session,
        workspace_id: uuid.UUID,
        *,
        incoming_bytes: int,
        settings: Settings | None = None,
    ) -> QuotaUsage:
        """Raise QuotaExceededError if the file or workspace limits would be exceeded."""
        cfg = settings or get_settings()
        max_file_bytes = cfg.max_upload_mb * 1024 * 1024
        if incoming_bytes > max_file_bytes:
            raise QuotaExceededError(
                f"File exceeds max upload size of {cfg.max_upload_mb} MB."
            )

        usage = self.get_quota_usage(session, workspace_id)
        if usage.used_documents + 1 > usage.max_documents:
            raise QuotaExceededError(
                f"Workspace document limit reached ({usage.max_documents} documents)."
            )
        if usage.used_bytes + incoming_bytes > usage.max_storage_bytes:
            raise QuotaExceededError(
                f"Workspace storage limit exceeded ({usage.max_mb} MB max)."
            )
        if usage.used_pages >= usage.max_pages:
            raise QuotaExceededError(
                f"Workspace page limit reached ({usage.max_pages} pages)."
            )
        return usage

    def check_page_quota(
        self,
        session: Session,
        workspace_id: uuid.UUID,
        *,
        added_pages: int,
    ) -> None:
        usage = self.get_quota_usage(session, workspace_id)
        if usage.used_pages + added_pages > usage.max_pages:
            total = usage.used_pages + added_pages
            raise QuotaExceededError(
                f"Workspace page limit exceeded ({total} > {usage.max_pages})."
            )
