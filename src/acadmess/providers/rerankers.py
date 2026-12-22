"""Cross-encoder reranker abstraction and local BGE reranker implementation."""

import math
from typing import Any, Protocol

from acadmess.config import Settings, get_settings
from acadmess.providers.embeddings import resolve_device


def _sigmoid(logit: float) -> float:
    clamped = max(-50.0, min(50.0, float(logit)))
    return 1.0 / (1.0 + math.exp(-clamped))


class RerankerProvider(Protocol):
    """Interface for query-passage relevance reranking."""

    @property
    def is_active(self) -> bool: ...

    def score_pairs(self, query: str, texts: list[str]) -> list[float]:
        """Return relevance scores in [0, 1] aligned with ``texts``."""
        ...


class NoOpRerankerProvider:
    """Used when reranking is disabled via configuration."""

    @property
    def is_active(self) -> bool:
        return False

    def score_pairs(self, query: str, texts: list[str]) -> list[float]:
        return []


class CrossEncoderRerankerProvider:
    """Local CrossEncoder reranker (default: BAAI/bge-reranker-base)."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-base",
        *,
        device: str = "auto",
        batch_size: int = 16,
        model: Any | None = None,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self._model = model

    @property
    def is_active(self) -> bool:
        return True

    def _get_model(self) -> Any:
        if self._model is None:
            import torch
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(
                self.model_name,
                device=resolve_device(self.device),
                activation_fn=torch.nn.Identity(),
            )
        return self._model

    def score_pairs(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        model = self._get_model()
        pairs = [(query, text) for text in texts]
        raw_scores = model.predict(pairs, batch_size=self.batch_size, show_progress_bar=False)
        return [_sigmoid(float(s)) for s in raw_scores]


def build_reranker_provider(settings: Settings | None = None) -> RerankerProvider:
    """Construct configured RerankerProvider or NoOpRerankerProvider when disabled."""
    cfg = settings or get_settings()
    if not cfg.reranker_enabled:
        return NoOpRerankerProvider()
    return CrossEncoderRerankerProvider(
        model_name=cfg.reranker_model,
        device=cfg.embedding_device,
    )
