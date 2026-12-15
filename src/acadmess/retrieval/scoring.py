"""Reciprocal Rank Fusion, subject ambiguity detection, and evidence confidence gating."""

from collections import defaultdict
from typing import Literal

from acadmess.retrieval.models import (
    AmbiguousSubjectCandidate,
    RetrievedHit,
    SearchCandidate,
)


def reciprocal_rank_fusion(
    ranked_lists: list[list[tuple[str, float]]],
    *,
    k: int = 60,
) -> dict[str, float]:
    """Combine multiple ranked lists into fused RRF scores keyed by candidate ID."""
    scores: dict[str, float] = defaultdict(float)
    for ranked in ranked_lists:
        for rank_idx, (key, _raw_score) in enumerate(ranked, start=1):
            scores[key] += 1.0 / (k + rank_idx)
    return dict(scores)


def detect_subject_ambiguity(
    candidates: list[SearchCandidate],
    *,
    min_score_ratio: float = 0.75,
) -> list[AmbiguousSubjectCandidate]:
    """Identify when top candidates span multiple courses with comparable strength."""
    if not candidates:
        return []

    by_subject: dict[str, AmbiguousSubjectCandidate] = {}
    for cand in candidates:
        sid = str(cand.citation.subject_id)
        score = cand.rrf_score
        if sid not in by_subject:
            by_subject[sid] = AmbiguousSubjectCandidate(
                subject_id=cand.citation.subject_id,
                code=cand.citation.subject_code,
                name=cand.citation.subject_name,
                hit_count=1,
                top_score=score,
            )
        else:
            existing = by_subject[sid]
            existing.hit_count += 1
            if score > existing.top_score:
                existing.top_score = score

    ranked = sorted(by_subject.values(), key=lambda c: c.top_score, reverse=True)
    if len(ranked) < 2:
        return []

    best = ranked[0].top_score
    if best <= 0:
        return []

    competitive = [item for item in ranked if item.top_score >= best * min_score_ratio]
    return competitive if len(competitive) >= 2 else []


def classify_evidence_strength(
    hits: list[RetrievedHit],
    *,
    reranker_active: bool,
) -> Literal["high", "medium", "low", "none"]:
    """Assess whether retrieved evidence genuinely supports answering the query."""
    if not hits:
        return "none"

    top = hits[0]
    if reranker_active and top.rerank_score is not None:
        score = top.rerank_score
        if score >= 0.65:
            return "high"
        if score >= 0.35:
            return "medium"
        if score >= 0.15:
            return "low"
        return "none"

    dense = top.dense_score or 0.0
    lexical = top.lexical_score or 0.0
    if dense >= 0.72 or lexical >= 0.35:
        return "high"
    if dense >= 0.55 or lexical >= 0.18:
        return "medium"
    if dense >= 0.40 or lexical > 0.0:
        return "low"
    return "none"
