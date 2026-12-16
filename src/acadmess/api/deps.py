"""FastAPI dependency container and request helpers."""

import hmac
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Annotated
from urllib.parse import quote

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.admin_sessions import ADMIN_COOKIE_NAME, verify_admin_session_token
from acadmess.config import Settings, get_settings
from acadmess.db.models import User
from acadmess.db.session import session_scope
from acadmess.ingestion.factory import build_ingestion_service
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.worker import IngestionWorker
from acadmess.providers.embeddings import EmbeddingProvider, build_embedding_provider
from acadmess.retrieval.context import ContextService
from acadmess.retrieval.factory import build_retrieval_service
from acadmess.retrieval.search import RetrievalService
from acadmess.services.courses import CourseService
from acadmess.services.users import UserService
from acadmess.services.workspaces import WorkspaceService
from acadmess.storage.base import StorageBackend
from acadmess.storage.local import LocalFilesystemStorage


@dataclass
class ApiContainer:
    """Service container attached to ``app.state.container``."""

    settings: Settings = field(default_factory=get_settings)
    session_provider: Callable[[], AbstractContextManager[Session]] = session_scope
    storage: StorageBackend | None = None
    course_service: CourseService = field(default_factory=CourseService)
    user_service: UserService = field(default_factory=UserService)
    workspace_service: WorkspaceService = field(default_factory=WorkspaceService)
    context_service: ContextService = field(default_factory=ContextService)
    ingestion_service: IngestionService | None = None
    ingestion_worker: IngestionWorker | None = None
    embedding_provider: EmbeddingProvider | None = None
    retrieval_service: RetrievalService | None = None

    def get_storage(self) -> StorageBackend:
        if self.storage is None:
            self.storage = LocalFilesystemStorage(self.settings.storage_root)
        return self.storage

    def get_ingestion_service(self, *, with_embeddings: bool = True) -> IngestionService:
        if self.ingestion_service is not None:
            return self.ingestion_service
        return build_ingestion_service(self.settings, with_embeddings=with_embeddings)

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


def _check_admin_request(request: Request, container: ApiContainer) -> None:
    """Validate admin access when org_mode is enabled."""
    cfg = container.settings
    if not cfg.org_mode:
        return

    # Optional static Bearer token for automated admin CLI scripts
    auth_header = request.headers.get("authorization", "")
    scheme, _, provided = auth_header.partition(" ")
    if (
        cfg.api_bearer_token
        and scheme.lower() == "bearer"
        and provided
        and hmac.compare_digest(provided.strip(), cfg.api_bearer_token.strip())
    ):
        return

    cookie_token = request.cookies.get(ADMIN_COOKIE_NAME)
    if not cookie_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
        )

    claims = verify_admin_session_token(cookie_token, cfg.session_secret)
    if claims is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired admin session.",
        )

    with container.session_provider() as session:
        user = session.scalar(select(User).where(User.id == claims.user_id))
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Admin account is inactive or missing.",
            )
        if user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin privileges required.",
            )


def require_admin_api(request: Request, container: ContainerDep) -> ApiContainer:
    """Require an authenticated admin session (or admin Bearer token) on REST APIs."""
    _check_admin_request(request, container)
    return container


def require_admin_ui(request: Request, container: ContainerDep) -> ApiContainer:
    """Require an admin session on HTML pages, redirecting browsers to /admin/login."""
    try:
        _check_admin_request(request, container)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            path = request.url.path
            target = "/admin/login"
            if path and path != "/":
                target = f"/admin/login?next={quote(path, safe='/')}"
            raise HTTPException(
                status_code=status.HTTP_303_SEE_OTHER,
                headers={"Location": target},
            ) from exc
        raise
    return container


AdminApiDep = Annotated[ApiContainer, Depends(require_admin_api)]
AdminUiDep = Annotated[ApiContainer, Depends(require_admin_ui)]
