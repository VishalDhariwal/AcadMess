"""Pydantic request and response schemas for the management REST API."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SubjectCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    university: str = Field("Default", min_length=1, max_length=128)
    term: str | None = None
    description: str | None = None
    aliases: list[str] = Field(default_factory=list)


class SubjectOut(BaseModel):
    id: uuid.UUID
    university: str = "Default"
    code: str
    name: str
    term: str | None = None
    description: str | None = None
    aliases: list[str] = Field(default_factory=list)


class SemesterCourseCreate(BaseModel):
    university: str = Field("Default", min_length=1, max_length=128)
    program: str = Field(..., min_length=1, max_length=128)
    semester: int = Field(..., ge=1, le=8)
    subject_code: str = Field(..., min_length=1, max_length=64)
    is_elective: bool = False
    elective_group: str | None = None


class SemesterCourseUpdate(BaseModel):
    is_elective: bool | None = None
    elective_group: str | None = None
    semester: int | None = Field(None, ge=1, le=8)


class SemesterCourseOut(BaseModel):
    id: uuid.UUID
    university: str
    program: str
    semester: int
    subject_id: uuid.UUID
    subject_code: str
    subject_name: str
    is_elective: bool
    elective_group: str | None = None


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
    is_published: bool | None = None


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
    is_published: bool = True
    version_group_id: uuid.UUID | None = None
    version_number: int = 1
    previous_version_id: uuid.UUID | None = None
    file_size_bytes: int = 0
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class IngestionJobOut(BaseModel):
    job_id: uuid.UUID
    document_id: uuid.UUID
    status: str
    stage: str
    error_message: str | None = None
    stats_json: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None
    total_pages: int = 0
    ingestion_status: str = "queued"
    title: str | None = None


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
