"""FastAPI dependency container and request helpers."""

import hmac
import threading
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Annotated
from urllib.parse import quote

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.admin_sessions import ADMIN_COOKIE_NAME, verify_admin_session_token
from acadmess.auth.policy import AccessPolicy
from acadmess.config import Settings, get_settings
from acadmess.db.models import Subject, User, Workspace, WorkspaceMembership
from acadmess.db.session import session_scope
from acadmess.ingestion.factory import build_ingestion_service
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.worker import IngestionWorker
from acadmess.local_mode import ensure_local_owner
from acadmess.providers.embeddings import EmbeddingProvider, build_embedding_provider
from acadmess.retrieval.context import ContextService
from acadmess.retrieval.factory import build_retrieval_service
from acadmess.retrieval.search import RetrievalService
from acadmess.services.courses import CourseService
from acadmess.services.groups import StudyGroupService
from acadmess.services.users import UserService
from acadmess.services.workspaces import WorkspaceService
from acadmess.storage.base import StorageBackend
from acadmess.storage.factory import build_storage_backend


@dataclass
class ApiContainer:
    """Service container attached to ``app.state.container``."""

    settings: Settings = field(default_factory=get_settings)
    session_provider: Callable[[], AbstractContextManager[Session]] = session_scope
    storage: StorageBackend | None = None
    course_service: CourseService = field(default_factory=CourseService)
    user_service: UserService = field(default_factory=UserService)
    workspace_service: WorkspaceService = field(default_factory=WorkspaceService)
    group_service: StudyGroupService = field(default_factory=StudyGroupService)
    context_service: ContextService = field(default_factory=ContextService)
    ingestion_service: IngestionService | None = None
    ingestion_worker: IngestionWorker | None = None
    embedding_provider: EmbeddingProvider | None = None
    retrieval_service: RetrievalService | None = None
    _ingestion_services: dict[bool, IngestionService] = field(default_factory=dict, repr=False)
    _ingestion_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def get_storage(self) -> StorageBackend:
        if self.storage is None:
            self.storage = build_storage_backend(self.settings)
        return self.storage

    def get_ingestion_service(self, *, with_embeddings: bool = True) -> IngestionService:
        if self.ingestion_service is not None:
            return self.ingestion_service
        with self._ingestion_lock:
            cached = self._ingestion_services.get(with_embeddings)
            if cached is None:
                cached = build_ingestion_service(
                    self.settings,
                    with_embeddings=with_embeddings,
                    progress_session_provider=self.session_provider,
                )
                self._ingestion_services[with_embeddings] = cached
            return cached

    def get_ingestion_worker(self) -> IngestionWorker:
        if self.ingestion_worker is None:
            self.ingestion_worker = IngestionWorker(
                session_provider=self.session_provider,
                storage=self.get_storage(),
                ingestion_service_factory=lambda embed: self.get_ingestion_service(
                    with_embeddings=embed
                ),
                settings=self.settings,
                workspace_service=self.workspace_service,
            )
        return self.ingestion_worker

    def shutdown_worker(self) -> None:
        if self.ingestion_worker is not None:
            self.ingestion_worker.shutdown(wait=True)

    def get_embedding_provider(self) -> EmbeddingProvider:
        if self.embedding_provider is None:
            self.embedding_provider = build_embedding_provider(self.settings)
        return self.embedding_provider

    def get_retrieval_service(self) -> RetrievalService:
        if self.retrieval_service is None:
            self.retrieval_service = build_retrieval_service(self.settings)
        return self.retrieval_service


def get_container(request: Request) -> ApiContainer:
    """FastAPI dependency returning the active ApiContainer."""
    return request.app.state.container


ContainerDep = Annotated[ApiContainer, Depends(get_container)]


WORKSPACE_COOKIE_NAME = "acadmess_workspace_id"


@dataclass
class PortalContext:
    """Authenticated portal user, active workspace, membership role, and allowed subjects."""

    container: ApiContainer
    user: User | None = None
    memberships: list[tuple[Workspace, WorkspaceMembership]] = field(default_factory=list)
    active_workspace: Workspace | None = None
    active_membership: WorkspaceMembership | None = None
    role: str = "anonymous"
    allowed_subject_ids: set[uuid.UUID] | None = None

    @property
    def is_workspace_scoped(self) -> bool:
        return self.active_workspace is not None

    @property
    def active_workspace_id(self) -> uuid.UUID | None:
        return self.active_workspace.id if self.active_workspace is not None else None

    @property
    def can_manage_workspace(self) -> bool:
        return self.role in {"owner", "admin"}

    @property
    def can_manage_university_admin(self) -> bool:
        if self.role != "admin":
            return False
        return self.active_workspace is None or self.active_workspace.kind == "university"

    @property
    def can_manage_group(self) -> bool:
        return (
            self.active_workspace is not None
            and self.active_workspace.kind == "group"
            and self.role == "owner"
        )

    @property
    def can_edit_courses(self) -> bool:
        return self.role in {"owner", "admin", "teacher", "contributor"}

    @property
    def can_create_subject(self) -> bool:
        return self.role in {"owner", "admin", "teacher", "contributor"}

    @property
    def include_unpublished(self) -> bool:
        return self.role in {"owner", "admin", "teacher", "contributor"}

    def can_modify_document(self, doc: object) -> bool:
        """Enforce contributor own-upload protection inside collaborative Study Groups."""
        if self.role in {"owner", "admin", "teacher"}:
            return True
        if self.role == "contributor":
            uploader_id = getattr(doc, "uploaded_by_user_id", None)
            return self.user is not None and uploader_id == self.user.id
        return False

    def assert_subject_access(self, subject: Subject | None, *, write: bool = False) -> None:
        """Enforce workspace membership, teacher instructor assignment, and student read-only."""
        if subject is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
        if write and not self.can_edit_courses:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Write access is not allowed for students.",
            )
        if self.active_workspace is not None:
            if (
                subject.workspace_id is not None
                and subject.workspace_id != self.active_workspace.id
            ) or (
                subject.workspace_id is None
                and subject.university != self.active_workspace.name
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Subject belongs to a different workspace.",
                )
        if self.allowed_subject_ids is not None and subject.id not in self.allowed_subject_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access this subject.",
            )


def _parse_requested_workspace_id(request: Request) -> uuid.UUID | None:
    raw = (
        request.headers.get("x-acadmess-workspace")
        or request.query_params.get("workspace_id")
        or request.cookies.get(WORKSPACE_COOKIE_NAME)
    )
    if not raw:
        return None
    try:
        return uuid.UUID(raw.strip())
    except ValueError:
        return None


def _select_active_membership(
    memberships: list[tuple[Workspace, WorkspaceMembership]],
    requested_ws_id: uuid.UUID | None,
) -> tuple[Workspace, WorkspaceMembership]:
    if requested_ws_id is not None:
        for ws, mem in memberships:
            if ws.id == requested_ws_id:
                return ws, mem
    return memberships[0]


def resolve_portal_context(request: Request, container: ApiContainer) -> PortalContext:
    """Resolve authenticated user, active workspace, role, and allowed subjects."""
    cfg = container.settings

    if cfg.deployment_mode == "local":
        user_id, workspace_id = ensure_local_owner(container)
        with container.session_provider() as session:
            user = session.scalar(select(User).where(User.id == user_id))
            workspace = session.scalar(select(Workspace).where(Workspace.id == workspace_id))
            membership = session.scalar(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    WorkspaceMembership.user_id == user_id,
                )
            )
            if user is None or workspace is None or membership is None:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="The local library could not be initialized.",
                )
            allowed_subjects = AccessPolicy._resolve_membership_subjects(
                session, user, workspace, membership
            )
            return PortalContext(
                container=container,
                user=user,
                memberships=[(workspace, membership)],
                active_workspace=workspace,
                active_membership=membership,
                role=membership.role,
                allowed_subject_ids=allowed_subjects,
            )

    # Static Bearer token is an explicit, deployment-configured admin credential.
    auth_header = request.headers.get("authorization", "")
    scheme, _, provided = auth_header.partition(" ")
    if (
        cfg.api_bearer_token
        and scheme.lower() == "bearer"
        and provided
        and hmac.compare_digest(provided.strip(), cfg.api_bearer_token.strip())
    ):
        return PortalContext(container=container, role="admin", allowed_subject_ids=None)

    cookie_token = request.cookies.get(ADMIN_COOKIE_NAME)
    if not cookie_token and cfg.dev_owner_mode and cfg.env_mode == "dev":
        return PortalContext(container=container, role="admin", allowed_subject_ids=None)

    if not cookie_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    claims = verify_admin_session_token(cookie_token, cfg.session_secret)
    if claims is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    requested_ws_id = _parse_requested_workspace_id(request)
    with container.session_provider() as session:
        user = session.scalar(select(User).where(User.id == claims.user_id))
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is inactive or missing.",
            )

        memberships = container.workspace_service.list_user_workspaces(
            session, user.id, active_only=True
        )
        if not memberships:
            if user.role == "admin":
                return PortalContext(
                    container=container,
                    user=user,
                    role="admin",
                    allowed_subject_ids=None,
                )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Workspace membership or admin privileges required.",
            )

        active_ws, active_mem = _select_active_membership(memberships, requested_ws_id)
        allowed_subjects = AccessPolicy._resolve_membership_subjects(
            session, user, active_ws, active_mem
        )
        return PortalContext(
            container=container,
            user=user,
            memberships=memberships,
            active_workspace=active_ws,
            active_membership=active_mem,
            role=active_mem.role,
            allowed_subject_ids=allowed_subjects,
        )


def require_portal_api(request: Request, container: ContainerDep) -> PortalContext:
    """Require an authenticated portal session on REST APIs."""
    return resolve_portal_context(request, container)


def require_portal_ui(request: Request, container: ContainerDep) -> PortalContext:
    """Require a portal session on HTML pages, redirecting browsers to /login."""
    try:
        return resolve_portal_context(request, container)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            path = request.url.path
            target = "/login"
            if path and path != "/":
                target = f"/login?next={quote(path, safe='')}"
            raise HTTPException(
                status_code=status.HTTP_303_SEE_OTHER,
                headers={"Location": target},
            ) from exc
        raise


def _check_admin_request(request: Request, container: ApiContainer) -> None:
    """Require a verified administrator account or explicit development owner mode."""
    ctx = resolve_portal_context(request, container)
    if (
        ctx.user is None
        and container.settings.dev_owner_mode
        and container.settings.env_mode == "dev"
    ):
        return
    if ctx.user is None and ctx.role == "admin" and container.settings.api_bearer_token:
        return
    if ctx.user is None or ctx.user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )


def require_admin_api(request: Request, container: ContainerDep) -> ApiContainer:
    """Require an authenticated admin session (or admin Bearer token) on REST APIs."""
    _check_admin_request(request, container)
    return container


def require_admin_ui(request: Request, container: ContainerDep) -> ApiContainer:
    """Require an admin session on HTML pages, redirecting browsers to /login."""
    try:
        _check_admin_request(request, container)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            path = request.url.path
            target = "/login"
            if path and path != "/":
                target = f"/login?next={quote(path, safe='')}"
            raise HTTPException(
                status_code=status.HTTP_303_SEE_OTHER,
                headers={"Location": target},
            ) from exc
        raise
    return container


PortalApiDep = Annotated[PortalContext, Depends(require_portal_api)]
PortalUiDep = Annotated[PortalContext, Depends(require_portal_ui)]
AdminApiDep = Annotated[ApiContainer, Depends(require_admin_api)]
AdminUiDep = Annotated[ApiContainer, Depends(require_admin_ui)]
