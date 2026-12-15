"""Golden retrieval evaluation harness computing Recall@K, MRR, and out-of-syllabus accuracy."""

import argparse
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from acadmess.db.session import session_scope
from acadmess.retrieval.factory import build_retrieval_service
from acadmess.retrieval.models import SearchResponse


class EvalCase(BaseModel):
    """Single golden evaluation question with expected course provenance."""

    id: str
    subject_code: str | None = None
    query: str
    expected_doc_title: str | None = None
    expected_page: int | None = None
    expect_in_syllabus: bool = True


@dataclass
class EvalSummary:
    """Aggregated retrieval quality metrics."""

    total_cases: int
    in_syllabus_cases: int
    out_of_syllabus_cases: int
    recall_at_k: float
    mrr: float
    out_of_syllabus_pass_rate: float


def load_eval_cases(dataset_path: Path) -> list[EvalCase]:
    """Load JSONL evaluation cases."""
    cases: list[EvalCase] = []
    for line in dataset_path.read_text(encoding="utf-8").splitlines():
        clean = line.strip()
        if clean:
            cases.append(EvalCase.model_validate_json(clean))
    return cases


def evaluate_responses(
    cases: list[EvalCase],
    responses: list[SearchResponse],
    *,
    k: int = 5,
) -> EvalSummary:
    """Compute Recall@K, MRR, and out-of-syllabus low-evidence pass rate."""
    in_hits = 0
    rr_sum = 0.0
    in_total = 0
    oos_pass = 0
    oos_total = 0

    for case, resp in zip(cases, responses, strict=True):
        if not case.expect_in_syllabus:
            oos_total += 1
            if resp.status == "no_results" or resp.evidence_strength in {"low", "none"}:
                oos_pass += 1
            continue

        in_total += 1
        top_hits = resp.hits[:k]
        matched_rank: int | None = None
        for rank, hit in enumerate(top_hits, start=1):
            doc_ok = (
                case.expected_doc_title is None
                or case.expected_doc_title.lower() in hit.citation.document_title.lower()
            )
            page_ok = (
                case.expected_page is None or hit.citation.page_number == case.expected_page
            )
            if doc_ok and page_ok:
                matched_rank = rank
                break
        if matched_rank is not None:
            in_hits += 1
            rr_sum += 1.0 / matched_rank

    return EvalSummary(
        total_cases=len(cases),
        in_syllabus_cases=in_total,
        out_of_syllabus_cases=oos_total,
        recall_at_k=(in_hits / in_total) if in_total else 0.0,
        mrr=(rr_sum / in_total) if in_total else 0.0,
        out_of_syllabus_pass_rate=(oos_pass / oos_total) if oos_total else 1.0,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Acadmess retrieval evaluation.")
    parser.add_argument("dataset", type=Path, help="Path to JSONL evaluation dataset")
    parser.add_argument("--k", type=int, default=5, help="Top-K cutoff for Recall@K")
    parser.add_argument("--no-rerank", action="store_true", help="Disable cross-encoder reranker")
    args = parser.parse_args()

    cases = load_eval_cases(args.dataset)
    service = build_retrieval_service(use_reranker=not args.no_rerank)
    responses: list[SearchResponse] = []
    with session_scope() as session:
        for case in cases:
            responses.append(
                service.search_materials(
                    session,
                    case.query,
                    subject_code=case.subject_code,
                    limit=args.k,
                )
            )

    summary = evaluate_responses(cases, responses, k=args.k)
    print(f"Total cases:               {summary.total_cases}")
    print(f"In-syllabus Recall@{args.k}:      {summary.recall_at_k:.3f}")
    print(f"In-syllabus MRR:           {summary.mrr:.3f}")
    print(f"Out-of-syllabus pass rate: {summary.out_of_syllabus_pass_rate:.3f}")


if __name__ == "__main__":
    main()
