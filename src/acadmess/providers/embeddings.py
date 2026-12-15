"""Embedding provider protocol and local BAAI/bge-base-en-v1.5 implementation."""

from typing import Any, Protocol

from acadmess.config import Settings, get_settings

BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


def resolve_device(requested: str = "auto") -> str:
    """Resolve compute device, preferring Apple Silicon MPS when available."""
    if requested != "auto":
        return requested
    import torch

    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


class EmbeddingProvider(Protocol):
    """Interface for dense vector embedding models."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Encode passage texts into normalized embedding vectors."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Encode a search query into a normalized embedding vector."""
        ...


class BgeEmbeddingProvider:
    """Local SentenceTransformer embedding provider tuned for BAAI/bge-base-en-v1.5."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-base-en-v1.5",
        *,
        dimension: int = 768,
        device: str = "auto",
        batch_size: int = 32,
        model: Any | None = None,
    ) -> None:
        self._model_name = model_name
        self._dimension = dimension
        self.device = device
        self.batch_size = batch_size
        self._model = model

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def _get_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(
                self._model_name,
                device=resolve_device(self.device),
            )
        return self._model

    def _format_query(self, query: str) -> str:
        clean = query.strip()
        if "bge-" in self._model_name.lower() and "m3" not in self._model_name.lower():
            return f"{BGE_QUERY_INSTRUCTION}{clean}"
        return clean

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [vec.tolist() if hasattr(vec, "tolist") else list(vec) for vec in vectors]

    def embed_query(self, query: str) -> list[float]:
        model = self._get_model()
        formatted = self._format_query(query)
        vec = model.encode(
            formatted,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vec.tolist() if hasattr(vec, "tolist") else list(vec)


def build_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    """Construct the configured EmbeddingProvider."""
    cfg = settings or get_settings()
    return BgeEmbeddingProvider(
        model_name=cfg.embedding_model,
        dimension=cfg.embedding_dim,
        device=cfg.embedding_device,
    )
