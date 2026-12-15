"""Factories for constructing configured retrieval and indexing services."""

from acadmess.config import Settings, get_settings
from acadmess.providers.embeddings import build_embedding_provider
from acadmess.providers.rerankers import build_reranker_provider
from acadmess.retrieval.indexer import EmbeddingIndexer
from acadmess.retrieval.search import RetrievalService


def build_embedding_indexer(settings: Settings | None = None) -> EmbeddingIndexer:
    """Build an EmbeddingIndexer backed by the configured embedding model."""
    cfg = settings or get_settings()
    return EmbeddingIndexer(build_embedding_provider(cfg))


def build_retrieval_service(
    settings: Settings | None = None,
    *,
    use_reranker: bool | None = None,
) -> RetrievalService:
    """Build a RetrievalService wired with configured embedding and reranker providers."""
    cfg = settings or get_settings()
    if use_reranker is False:
        cfg = cfg.model_copy(update={"reranker_enabled": False})
    return RetrievalService(
        embedding_provider=build_embedding_provider(cfg),
        reranker_provider=build_reranker_provider(cfg),
    )
