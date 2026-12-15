"""Pydantic request and response schemas for the management REST API."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SubjectCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    term: str | None = None
    description: str | None = None
    aliases: list[str] = Field(default_factory=list)


class SubjectOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    term: str | None = None
    description: str | None = None
    aliases: list[str] = Field(default_factory=list)


class UnitCreate(BaseModel):
    unit_order: int = Field(..., ge=1)
    title: str = Field(..., min_length=1, max_length=255)
    summary: str | None = None


class UnitOut(BaseModel):
    id: uuid.UUID
    subject_id: uuid.UUID
    unit_order: int
    title: str
    summary: str | None = None


class DocumentUpdate(BaseModel):
    unit_id: uuid.UUID | None = None
    doc_order: int | None = None
    title: str | None = None


class DocumentOut(BaseModel):
    id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    doc_order: int
    title: str
    doc_type: str
    source_filename: str
    total_pages: int
    ingestion_status: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class AssetUpdate(BaseModel):
    asset_type: str | None = None
    title: str | None = None
    description: str | None = None
    extracted_latex: str | None = None
    confidence: str | None = None
    reembed: bool = True


class AssetOut(BaseModel):
    id: uuid.UUID
    page_id: uuid.UUID
    asset_index: int
    asset_type: str
    title: str | None = None
    description: str
    extracted_latex: str | None = None
    confidence: str
    image_storage_key: str
