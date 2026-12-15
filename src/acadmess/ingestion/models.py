"""Intermediate data models produced by document parsers prior to DB persistence."""

from typing import Any

from pydantic import BaseModel, Field


class ExtractedTable(BaseModel):
    """Structured table extracted from a single slide or page."""

    table_index: int
    caption: str | None = None
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    markdown_table: str = ""
    summary_text: str = ""


class ExtractedAsset(BaseModel):
    """Extracted visual asset (image, diagram crop, or equation crop) with raw bytes."""

    asset_index: int
    asset_type: str = "image"
    title: str | None = None
    description: str = ""
    extracted_latex: str | None = None
    image_bytes: bytes
    image_ext: str = "png"
    bbox_json: dict[str, Any] | None = None
    confidence: str = "unverified"


class ExtractedPage(BaseModel):
    """Normalized page or slide extracted from a document."""

    page_number: int
    slide_title: str | None = None
    section_heading: str | None = None
    raw_text: str = ""
    clean_markdown: str = ""
    speaker_notes: str | None = None
    rendered_image_bytes: bytes | None = None
    rendered_image_ext: str = "webp"
    has_visuals: bool = False
    has_tables: bool = False
    has_equations: bool = False
    visual_complexity: str = "low"
    tables: list[ExtractedTable] = Field(default_factory=list)
    assets: list[ExtractedAsset] = Field(default_factory=list)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class ExtractedDocument(BaseModel):
    """Complete parsed representation of an uploaded file."""

    title: str
    source_mime_type: str
    pages: list[ExtractedPage] = Field(default_factory=list)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class ChunkDraft(BaseModel):
    """Chunk ready for persistence and later embedding generation."""

    chunk_index: int
    chunk_type: str = "text"
    heading_path: str | None = None
    content: str
    contextual_text: str
    bbox_json: dict[str, Any] | None = None
