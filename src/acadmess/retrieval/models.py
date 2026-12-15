"""Pydantic schemas for retrieval results, citations, outlines, and page context."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """Canonical academic provenance for any retrieved content."""

    subject_id: uuid.UUID
    subject_code: str
    subject_name: str
    unit_order: int | None = None
    unit_title: str | None = None
    document_id: uuid.UUID
    document_title: str
    doc_type: str
    doc_order: int = 0
    page_id: uuid.UUID
    page_number: int
    slide_title: str | None = None


class SearchCandidate(BaseModel):
    """Internal candidate aggregated from dense and lexical retrieval."""

    candidate_key: str
    source_kind: Literal["chunk", "table", "visual_asset"]
    item_id: uuid.UUID
    citation: Citation
    snippet: str
    scoring_text: str
    chunk_type: str | None = None
    dense_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float = 0.0
    rerank_score: float | None = None
    has_visuals: bool = False
    has_tables: bool = False
    has_equations: bool = False
    rendered_image_key: str | None = None
    asset_ids: list[uuid.UUID] = Field(default_factory=list)


class RetrievedHit(BaseModel):
    """Public search result returned to callers and MCP tools."""

    hit_id: uuid.UUID
    source_kind: Literal["chunk", "table", "visual_asset"]
    citation: Citation
    snippet: str
    chunk_type: str | None = None
    dense_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float
    rerank_score: float | None = None
    final_score: float
    has_visuals: bool = False
    has_tables: bool = False
    has_equations: bool = False
    rendered_image_key: str | None = None
    asset_ids: list[uuid.UUID] = Field(default_factory=list)


class AmbiguousSubjectCandidate(BaseModel):
    """Candidate subject surfaced when an unscoped query spans multiple courses."""

    subject_id: uuid.UUID
    code: str
    name: str
    hit_count: int
    top_score: float


class SearchResponse(BaseModel):
    """Course-aware search response with evidence confidence and ambiguity metadata."""

    query: str
    status: Literal["ok", "ambiguous_subject", "no_results"]
    evidence_strength: Literal["high", "medium", "low", "none"]
    ambiguous_subjects: list[AmbiguousSubjectCandidate] = Field(default_factory=list)
    hits: list[RetrievedHit] = Field(default_factory=list)
    guidance: str | None = None


class TableContext(BaseModel):
    """Structured table attached to a hydrated slide/page."""

    table_id: uuid.UUID
    table_index: int
    caption: str | None = None
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    markdown_table: str


class VisualAssetContext(BaseModel):
    """Visual asset metadata attached to a hydrated slide/page."""

    asset_id: uuid.UUID
    asset_index: int
    asset_type: str
    title: str | None = None
    description: str = ""
    extracted_latex: str | None = None
    image_storage_key: str
    confidence: str = "unverified"


class PageContext(BaseModel):
    """Complete parent slide or page context for grounded tutoring."""

    citation: Citation
    clean_markdown: str
    speaker_notes: str | None = None
    rendered_image_key: str | None = None
    has_visuals: bool = False
    has_tables: bool = False
    has_equations: bool = False
    tables: list[TableContext] = Field(default_factory=list)
    visual_assets: list[VisualAssetContext] = Field(default_factory=list)


class OutlinePageSummary(BaseModel):
    """Lightweight page/slide entry inside a course outline."""

    page_id: uuid.UUID
    page_number: int
    slide_title: str | None = None
    has_visuals: bool = False
    has_tables: bool = False
    has_equations: bool = False


class OutlineDocument(BaseModel):
    """Document entry inside a course outline."""

    document_id: uuid.UUID
    doc_order: int
    title: str
    doc_type: str
    total_pages: int
    pages: list[OutlinePageSummary] = Field(default_factory=list)


class OutlineUnit(BaseModel):
    """Ordered unit inside a course outline."""

    unit_id: uuid.UUID | None = None
    unit_order: int
    title: str
    summary: str | None = None
    documents: list[OutlineDocument] = Field(default_factory=list)


class CourseOutline(BaseModel):
    """Full ordered syllabus/lecture hierarchy for a subject."""

    subject_id: uuid.UUID
    code: str
    name: str
    term: str | None = None
    description: str | None = None
    units: list[OutlineUnit] = Field(default_factory=list)
