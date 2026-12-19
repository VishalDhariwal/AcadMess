"""Benchmark token usage: full-document upload vs. AcadMess MCP retrieval."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import httpx
from sqlalchemy import select

from acadmess.config import get_settings
from acadmess.db.models import Document, DocumentPage, Subject
from acadmess.db.session import create_session_factory
from acadmess.retrieval.factory import build_retrieval_service


def _count_tokens(text: str) -> tuple[int, str]:
    """Return exact o200k_base token count when tiktoken is installed, else ~4 chars/token."""
    try:
        import tiktoken  # type: ignore[import-not-found]

        enc = tiktoken.get_encoding("o200k_base")
        return len(enc.encode(text)), "tiktoken:o200k_base"
    except ImportError:
        return max(1, len(text) // 4), "approx:chars/4"


def _call_openai_responses(api_key: str, *, model: str, prompt: str) -> dict[str, Any]:
    """Run one low-cost OpenAI Responses API call and return usage + model info."""
    resp = httpx.post(
        "https://api.openai.com/v1/responses",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "input": prompt,
            "max_output_tokens": 150,
        },
        timeout=60.0,
    )
    resp.raise_for_status()
    return resp.json()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare token usage: full document(s) vs. AcadMess MCP retrieval."
    )
    parser.add_argument(
        "--subject", help="Subject code (defaults to first subject with ready docs)"
    )
    parser.add_argument(
        "--query",
        default="Summarize the key definitions, concepts, and formulas covered in this course.",
        help="Representative exam-prep query to test retrieval",
    )
    parser.add_argument("--top-k", type=int, default=5, help="MCP retrieval top_k")
    parser.add_argument(
        "--live-openai",
        action="store_true",
        help="Also run 2 live gpt-4o-mini API calls using $OPENAI_API_KEY (~$0.005)",
    )
    parser.add_argument("--model", default="gpt-4o-mini", help="OpenAI model for --live-openai")
    args = parser.parse_args()

    settings = get_settings()
    session_factory = create_session_factory(settings.database_url)
    retrieval = build_retrieval_service(settings=settings, session_factory=session_factory)

    with session_factory() as session:
        subject_stmt = select(Subject).order_by(Subject.code.asc())
        if args.subject:
            subject_stmt = subject_stmt.where(Subject.code == args.subject)
        subjects = list(session.scalars(subject_stmt).all())

        chosen_subject: Subject | None = None
        docs: list[Document] = []
        for sub in subjects:
            ready_docs = list(
                session.scalars(
                    select(Document).where(
                        Document.subject_id == sub.id,
                        Document.status == "ready",
                    )
                ).all()
            )
            if ready_docs:
                chosen_subject = sub
                docs = ready_docs
                break

        if chosen_subject is None:
            print("No ready documents found in the database. Upload a document first.")
            return 1

        doc_texts: list[tuple[str, int, str]] = []
        for doc in docs:
            pages = list(
                session.scalars(
                    select(DocumentPage)
                    .where(DocumentPage.document_id == doc.id)
                    .order_by(DocumentPage.page_number.asc())
                ).all()
            )
            full_doc_text = "\n\n".join(
                f"[Page {p.page_number}]\n{(p.markdown_text or p.raw_text or '').strip()}"
                for p in pages
            )
            doc_texts.append((doc.title, doc.page_count, full_doc_text))

        full_subject_text = "\n\n---\n\n".join(text for _, _, text in doc_texts)
        largest_doc_title, largest_doc_pages, largest_doc_text = max(
            doc_texts, key=lambda item: len(item[2])
        )

    search_result = retrieval.search(
        query=args.query,
        subject=chosen_subject.code,
        top_k=args.top_k,
        allowed_subject_ids={chosen_subject.id},
    )
    mcp_payload = json.dumps(search_result.model_dump(mode="json"), ensure_ascii=False)

    subj_tokens, method = _count_tokens(full_subject_text)
    doc_tokens, _ = _count_tokens(largest_doc_text)
    mcp_tokens, _ = _count_tokens(mcp_payload)

    vs_subj_pct = (1.0 - (mcp_tokens / max(1, subj_tokens))) * 100.0
    vs_doc_pct = (1.0 - (mcp_tokens / max(1, doc_tokens))) * 100.0

    print(f"Subject: {chosen_subject.code} — {chosen_subject.name} ({len(docs)} ready docs)")
    print(f"Query:   {args.query}")
    print(f"Counter: {method}\n")
    print(f"  Full Subject Baseline ({len(docs)} docs):          {subj_tokens:>8,} tokens")
    print(
        f"  Largest Single Deck ({largest_doc_title}, {largest_doc_pages}p): "
        f"{doc_tokens:>8,} tokens"
    )
    print(f"  AcadMess MCP (top_k={args.top_k}):               {mcp_tokens:>8,} tokens")
    print(f"\n  Savings vs Full Subject: {vs_subj_pct:6.2f}%")
    print(f"  Savings vs Single Deck:  {vs_doc_pct:6.2f}%")

    if args.live_openai:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            print("\nERROR: Set OPENAI_API_KEY in your environment to use --live-openai.")
            return 2

        baseline_prompt = (
            f"Answer using these course slides:\n\n{largest_doc_text}\n\nQuestion: {args.query}"
        )
        mcp_prompt = (
            f"Answer using these retrieved MCP excerpts:\n\n{mcp_payload}\n\n"
            f"Question: {args.query}"
        )

        print(f"\nRunning 2 live OpenAI API calls ({args.model})...")
        r_base = _call_openai_responses(api_key, model=args.model, prompt=baseline_prompt)
        r_mcp = _call_openai_responses(api_key, model=args.model, prompt=mcp_prompt)

        in_base = int(r_base.get("usage", {}).get("input_tokens", 0))
        in_mcp = int(r_mcp.get("usage", {}).get("input_tokens", 0))
        live_pct = (1.0 - (in_mcp / max(1, in_base))) * 100.0
        print(f"  OpenAI API Full-Deck input_tokens: {in_base:>8,}")
        print(f"  OpenAI API AcadMess MCP input_tokens: {in_mcp:>8,}")
        print(f"  Live API Token Savings:            {live_pct:6.2f}%")

    return 0


if __name__ == "__main__":
    sys.exit(main())
