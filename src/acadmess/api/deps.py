"""FastAPI dependency container and request helpers."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from acadmess.config import Settings, get_settings
from acadmess.db.session import session_scope
from acadmess.ingestion.factory import build_ingestion_service
from acadmess.ingestion.pipeline import IngestionService
from acadmess.providers.embeddings import EmbeddingProvider, build_embedding_provider
from acadmess.retrieval.context import ContextService
from acadmess.retrieval.factory import build_retrieval_service
from acadmess.retrieval.search import RetrievalService
from acadmess.services.courses import CourseService
from acadmess.storage.base import StorageBackend
from acadmess.storage.local import LocalFilesystemStorage


@dataclass
class ApiContainer:
    """Service container attached to ``app.state.container``."""

    settings: Settings = field(default_factory=get_settings)
    session_provider: Callable[[], AbstractContextManager[Session]] = session_scope
    storage: StorageBackend | None = None
    course_service: CourseService = field(default_factory=CourseService)
    context_service: ContextService = field(default_factory=ContextService)
    ingestion_service: IngestionService | None = None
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
