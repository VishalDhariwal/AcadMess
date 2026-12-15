"""Structure-aware, page-bounded parent-child chunker."""

import re

from acadmess.ingestion.models import ChunkDraft, ExtractedPage

_DEFINITION_RE = re.compile(r"(?im)^\s*(?:#+\s*)?(definition|def\.|theorem|lemma|corollary)\b")
_EXAMPLE_RE = re.compile(r"(?im)^\s*(?:#+\s*)?(example|worked example|exercise)\b")
_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$")


def build_context_prefix(
    *,
    subject_code: str,
    subject_name: str,
    doc_title: str,
    page_number: int,
    slide_title: str | None = None,
    unit_title: str | None = None,
) -> str:
    """Create the contextual retrieval header prepended to indexed chunks."""
    parts = [f"Course: {subject_code} - {subject_name}"]
    if unit_title:
        parts.append(f"Unit: {unit_title}")
    parts.append(f"Document: {doc_title}")
    page_label = f"Page {page_number}"
    if slide_title:
        page_label += f": {slide_title}"
    parts.append(page_label)
    return "[" + " | ".join(parts) + "]"


def _infer_chunk_type(text: str, heading: str | None) -> str:
    target = f"{heading or ''}\n{text}"
    if _DEFINITION_RE.search(target):
        return "definition"
    if _EXAMPLE_RE.search(target):
        return "example"
    if "$$" in text or "\\begin{" in text:
        return "equation"
    return "text"


def _split_blocks_by_headings(markdown: str) -> list[tuple[str | None, str]]:
    """Group markdown paragraphs under their nearest heading."""
    paragraphs = [p.strip() for p in markdown.split("\n\n") if p.strip()]
    sections: list[tuple[str | None, list[str]]] = []
    current_heading: str | None = None
    current_paras: list[str] = []

    for para in paragraphs:
        first_line = para.splitlines()[0].strip()
        match = _HEADING_RE.match(first_line)
        if match:
            if current_paras:
                sections.append((current_heading, current_paras))
                current_paras = []
            current_heading = match.group(2).strip()
            current_paras.append(para)
        else:
            current_paras.append(para)

    if current_paras:
        sections.append((current_heading, current_paras))
    return [(h, "\n\n".join(ps)) for h, ps in sections]


def _split_oversized_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split long section text along paragraph/sentence boundaries."""
    if len(text) <= max_chars:
        return [text]

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            start = 0
            step = max(1, max_chars - overlap_chars)
            while start < len(para):
                chunks.append(para[start : start + max_chars].strip())
                if start + max_chars >= len(para):
                    break
                start += step
            continue

        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            tail = current[-overlap_chars:].strip() if overlap_chars > 0 and current else ""
            if tail and len(tail) + len(para) < max_chars:
                current = f"{tail}\n\n{para}".strip()
            else:
                current = para

    if current:
        chunks.append(current)
    return chunks


def chunk_page(
    page: ExtractedPage,
    *,
    subject_code: str,
    subject_name: str,
    doc_title: str,
    unit_title: str | None = None,
    max_chars: int = 1000,
    overlap_chars: int = 120,
) -> list[ChunkDraft]:
    """Produce page-bounded contextual ChunkDrafts from a single ExtractedPage."""
    prefix = build_context_prefix(
        subject_code=subject_code,
        subject_name=subject_name,
        doc_title=doc_title,
        page_number=page.page_number,
        slide_title=page.slide_title,
        unit_title=unit_title,
    )

    drafts: list[ChunkDraft] = []
    source_text = page.clean_markdown.strip() or page.raw_text.strip()

    if source_text:
        sections = _split_blocks_by_headings(source_text)
        for section_heading, section_body in sections:
            heading_path = section_heading or page.slide_title or page.section_heading
            for piece in _split_oversized_text(section_body, max_chars, overlap_chars):
                chunk_type = _infer_chunk_type(piece, heading_path)
                drafts.append(
                    ChunkDraft(
                        chunk_index=len(drafts),
                        chunk_type=chunk_type,
                        heading_path=heading_path,
                        content=piece,
                        contextual_text=f"{prefix}\n{piece}",
                    )
                )

    if page.speaker_notes and page.speaker_notes.strip():
        notes = page.speaker_notes.strip()
        drafts.append(
            ChunkDraft(
                chunk_index=len(drafts),
                chunk_type="speaker_note",
                heading_path=page.slide_title or page.section_heading,
                content=notes,
                contextual_text=f"{prefix} [Speaker Notes]\n{notes}",
            )
        )

    return drafts
