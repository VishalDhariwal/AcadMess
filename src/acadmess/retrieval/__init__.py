"""Course-aware hybrid retrieval, indexing, and context expansion."""

from acadmess.retrieval.context import ContextService
from acadmess.retrieval.factory import build_embedding_indexer, build_retrieval_service
from acadmess.retrieval.indexer import EmbeddingIndexer, IndexStats
from acadmess.retrieval.models import (
    AmbiguousSubjectCandidate,
    Citation,
    CourseOutline,
    OutlineDocument,
    OutlinePageSummary,
    OutlineUnit,
    PageContext,
    RetrievedHit,
    SearchCandidate,
    SearchResponse,
    TableContext,
    VisualAssetContext,
)
from acadmess.retrieval.scoring import (
    classify_evidence_strength,
    detect_subject_ambiguity,
    reciprocal_rank_fusion,
)
from acadmess.retrieval.search import CandidateStore, PostgresCandidateStore, RetrievalService

__all__ = [
    "AmbiguousSubjectCandidate",
    "CandidateStore",
    "Citation",
    "ContextService",
    "CourseOutline",
    "EmbeddingIndexer",
    "IndexStats",
    "OutlineDocument",
    "OutlinePageSummary",
    "OutlineUnit",
    "PageContext",
    "PostgresCandidateStore",
    "RetrievalService",
    "RetrievedHit",
    "SearchCandidate",
    "SearchResponse",
    "TableContext",
    "VisualAssetContext",
    "build_embedding_indexer",
    "build_retrieval_service",
    "classify_evidence_strength",
    "detect_subject_ambiguity",
    "reciprocal_rank_fusion",
]
