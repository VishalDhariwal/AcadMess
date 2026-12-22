"""Personal workspace provisioning, membership, and quota helpers."""

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from acadmess.config import Settings, get_settings
from acadmess.db.models import Document, User, Workspace, WorkspaceMembership
from acadmess.services.users import UserService

VALID_WORKSPACE_ROLES = {"owner", "admin"}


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
        if self.max_storage_bytes <= 0:
            return 0.0
        return round(self.max_storage_bytes / (1024 * 1024), 2)

    @property
    def percent_used(self) -> int:
        if self.max_storage_bytes <= 0:
            return 0
        return min(100, int((self.used_bytes * 100) / self.max_storage_bytes))


def slugify_workspace_name(name: str) -> str:
    """Convert an arbitrary workspace name into a URL-safe lowercase slug."""
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return (base or "workspace")[:110]


class WorkspaceService:
    """Manages personal workspaces, memberships, and quotas."""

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
        if kind != "personal":
            raise ValueError(f"Unsupported workspace kind {kind!r}.")
        cfg = settings or get_settings()
        ws = Workspace(
            slug=self._unique_slug(session, slug or name),
            name=name.strip(),
            kind="personal",
            owner_user_id=owner_user_id,
            max_storage_bytes=cfg.default_personal_max_storage_bytes,
            max_documents=cfg.default_personal_max_documents,
            max_pages=cfg.default_personal_max_pages,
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
        role: str = "owner",
        status: str = "active",
    ) -> WorkspaceMembership:
        """Create or update a user's role in a personal workspace."""
        if role not in VALID_WORKSPACE_ROLES:
            raise ValueError(f"Invalid workspace role {role!r}.")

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
                status=status,
            )
            session.add(membership)
        else:
            membership.role = role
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
            .order_by(Workspace.name)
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
        return list(res.all())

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
        return QuotaUsage(
            used_bytes=int(row[0] or 0) + int(ws.reserved_storage_bytes or 0),
            used_documents=int(row[1] or 0) + int(ws.reserved_document_count or 0),
            used_pages=int(row[2] or 0),
            max_storage_bytes=int(
                cfg.default_personal_max_storage_bytes
                if ws.max_storage_bytes is None
                else ws.max_storage_bytes
            ),
            max_documents=int(
                cfg.default_personal_max_documents if ws.max_documents is None else ws.max_documents
            ),
            max_pages=int(
                cfg.default_personal_max_pages if ws.max_pages is None else ws.max_pages
            ),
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
            raise QuotaExceededError(f"File exceeds max upload size of {cfg.max_upload_mb} MB.")

        usage = self.get_quota_usage(session, workspace_id)
        if usage.max_documents > 0 and usage.used_documents + 1 > usage.max_documents:
            raise QuotaExceededError(
                f"Workspace document limit reached ({usage.max_documents} documents)."
            )
        if (
            usage.max_storage_bytes > 0
            and usage.used_bytes + incoming_bytes > usage.max_storage_bytes
        ):
            raise QuotaExceededError(f"Workspace storage limit exceeded ({usage.max_mb} MB max).")
        if usage.max_pages > 0 and usage.used_pages >= usage.max_pages:
            raise QuotaExceededError(f"Workspace page limit reached ({usage.max_pages} pages).")
        return usage

    def reserve_upload_quota(
        self,
        session: Session,
        workspace_id: uuid.UUID,
        *,
        incoming_bytes: int,
        settings: Settings | None = None,
    ) -> QuotaUsage:
        """Atomically reserve workspace document and storage quota before accepting a file."""
        usage = self.check_upload_quota(
            session, workspace_id, incoming_bytes=incoming_bytes, settings=settings
        )
        workspace = session.scalar(
            select(Workspace).where(Workspace.id == workspace_id).with_for_update()
        )
        if workspace is None:
            raise QuotaExceededError("Workspace is unavailable.")
        usage = self.get_quota_usage(session, workspace_id)
        if (
            usage.max_storage_bytes > 0
            and usage.used_bytes + incoming_bytes > usage.max_storage_bytes
        ):
            raise QuotaExceededError(f"Workspace storage limit exceeded ({usage.max_mb} MB max).")
        if usage.max_documents > 0 and usage.used_documents + 1 > usage.max_documents:
            raise QuotaExceededError(
                f"Workspace document limit reached ({usage.max_documents} documents)."
            )
        workspace.reserved_storage_bytes = (
            int(workspace.reserved_storage_bytes or 0) + incoming_bytes
        )
        workspace.reserved_document_count = int(workspace.reserved_document_count or 0) + 1
        session.flush()
        return usage

    @staticmethod
    def release_upload_reservation(
        session: Session, workspace_id: uuid.UUID, *, reserved_bytes: int
    ) -> None:
        """Release a reservation after a stored document replaces it in quota usage."""
        workspace = session.scalar(
            select(Workspace).where(Workspace.id == workspace_id).with_for_update()
        )
        if workspace is None:
            return
        workspace.reserved_storage_bytes = max(
            0, int(workspace.reserved_storage_bytes or 0) - max(0, reserved_bytes)
        )
        workspace.reserved_document_count = max(0, int(workspace.reserved_document_count or 0) - 1)
        session.flush()

    def check_page_quota(
        self,
        session: Session,
        workspace_id: uuid.UUID,
        *,
        added_pages: int,
    ) -> None:
        usage = self.get_quota_usage(session, workspace_id)
        if usage.max_pages > 0 and usage.used_pages + added_pages > usage.max_pages:
            total = usage.used_pages + added_pages
            raise QuotaExceededError(
                f"Workspace page limit exceeded ({total} > {usage.max_pages})."
            )
