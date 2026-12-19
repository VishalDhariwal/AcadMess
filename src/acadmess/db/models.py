"""Relational, full-text, and pgvector ORM models for academic materials."""

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from acadmess.db.base import Base, TimestampMixin

# Matches BAAI/bge-base-en-v1.5 output dimension.
DEFAULT_EMBEDDING_DIM = 768


class Workspace(TimestampMixin, Base):
    """Isolated personal or university tenant workspace."""

    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), default="personal", nullable=False)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    max_storage_bytes: Mapped[int] = mapped_column(
        BigInteger,
        default=100 * 1024 * 1024,
        server_default=text("104857600"),
        nullable=False,
    )
    max_documents: Mapped[int] = mapped_column(
        Integer, default=25, server_default=text("25"), nullable=False
    )
    max_pages: Mapped[int] = mapped_column(
        Integer, default=1000, server_default=text("1000"), nullable=False
    )
    reserved_storage_bytes: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default=text("0"), nullable=False
    )
    reserved_document_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    is_discoverable: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    require_publish_approval: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    memberships: Mapped[list["WorkspaceMembership"]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    subjects: Mapped[list["Subject"]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    invite_codes: Mapped[list["WorkspaceInviteCode"]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )


class WorkspaceMembership(TimestampMixin, Base):
    """Membership linking a user to a workspace with role and optional academic scope."""

    __tablename__ = "workspace_memberships"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user_membership"),
        Index("ix_workspace_memberships_user", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), default="student", nullable=False)
    program: Mapped[str | None] = mapped_column(String(128))
    current_semester: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="memberships")
    user: Mapped["User"] = relationship(back_populates="memberships")


class WorkspaceInviteCode(TimestampMixin, Base):
    """Admin-issued invite code allowing students to join a university workspace."""

    __tablename__ = "workspace_invite_codes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="student", nullable=False)
    program: Mapped[str | None] = mapped_column(String(128), nullable=True)
    semester: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_uses: Mapped[int | None] = mapped_column(Integer)
    used_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="invite_codes")


class RateLimitBucket(Base):
    """Shared fixed-window counters used to throttle sensitive requests."""

    __tablename__ = "rate_limit_buckets"

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False)


class WorkspaceJoinRequest(TimestampMixin, Base):
    """Pending/reviewed join request for private discoverable Study Groups."""

    __tablename__ = "workspace_join_requests"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_workspace_join_request"),
        Index("ix_workspace_join_requests_ws_status", "workspace_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )


class Subject(TimestampMixin, Base):
    """Academic course or subject (e.g., CS401 - Natural Language Processing)."""

    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("workspace_id", "code", name="uq_subject_workspace_code"),
        Index("ix_subjects_workspace", "workspace_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE")
    )
    university: Mapped[str] = mapped_column(
        String(128), default="Default", server_default="Default", nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    term: Mapped[str | None] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(Text)
    aliases: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    syllabus_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    workspace: Mapped["Workspace | None"] = relationship(back_populates="subjects")
    units: Mapped[list["CourseUnit"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan", order_by="CourseUnit.unit_order"
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan", order_by="Document.doc_order"
    )
    offerings: Mapped[list["SemesterCourse"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )
    enrollments: Mapped[list["Enrollment"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )
    instructors: Mapped[list["SubjectInstructor"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )


class CourseUnit(TimestampMixin, Base):
    """Ordered module, week, or lecture unit within a subject."""

    __tablename__ = "course_units"
    __table_args__ = (UniqueConstraint("subject_id", "unit_order", name="uq_unit_order"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    unit_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)

    subject: Mapped["Subject"] = relationship(back_populates="units")
    documents: Mapped[list["Document"]] = relationship(back_populates="unit")


class Document(TimestampMixin, Base):
    """Uploaded study file (PDF, PPTX, or DOCX) belonging to a subject."""

    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_subject_sha", "subject_id", "file_sha256"),
        Index("ix_documents_subject_order", "subject_id", "doc_order"),
        Index("ix_documents_version_group", "version_group_id", "version_number"),
        Index("ix_documents_workspace", "workspace_id"),
        Index("ix_documents_uploaded_by", "uploaded_by_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE")
    )
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    unit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course_units.id", ondelete="SET NULL")
    )
    version_group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    version_number: Mapped[int] = mapped_column(
        Integer, default=1, server_default=text("1"), nullable=False
    )
    previous_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL")
    )
    doc_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(64), default="slides", nullable=False)
    source_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    source_mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default=text("0"), nullable=False
    )
    source_storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    total_pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ingestion_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    ingestion_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)
    is_published: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    subject: Mapped["Subject"] = relationship(back_populates="documents")
    unit: Mapped["CourseUnit | None"] = relationship(back_populates="documents")
    pages: Mapped[list["Page"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Page.page_number"
    )
    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class Page(TimestampMixin, Base):
    """Single rendered slide or document page preserving authoritative source provenance."""

    __tablename__ = "pages"
    __table_args__ = (UniqueConstraint("document_id", "page_number", name="uq_doc_page_num"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    slide_title: Mapped[str | None] = mapped_column(String(512))
    section_heading: Mapped[str | None] = mapped_column(String(512))
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    clean_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    speaker_notes: Mapped[str | None] = mapped_column(Text)
    rendered_image_key: Mapped[str | None] = mapped_column(String(1024))
    has_visuals: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_tables: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_equations: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    visual_complexity: Mapped[str] = mapped_column(String(32), default="low", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    document: Mapped["Document"] = relationship(back_populates="pages")
    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="page", cascade="all, delete-orphan", order_by="Chunk.chunk_index"
    )
    visual_assets: Mapped[list["VisualAsset"]] = relationship(
        back_populates="page", cascade="all, delete-orphan", order_by="VisualAsset.asset_index"
    )
    tables: Mapped[list["StructuredTable"]] = relationship(
        back_populates="page", cascade="all, delete-orphan", order_by="StructuredTable.table_index"
    )


class Chunk(TimestampMixin, Base):
    """Searchable child passage linked to its parent Page, Document, and Subject."""

    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("page_id", "chunk_index", name="uq_page_chunk_idx"),
        Index("ix_chunks_subject_doc", "subject_id", "document_id"),
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_chunks_tsv_gin", "tsv", postgresql_using="gin"),
        Index(
            "ix_chunks_content_trgm",
            "content",
            postgresql_using="gin",
            postgresql_ops={"content": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    page_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pages.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_type: Mapped[str] = mapped_column(String(64), default="text", nullable=False)
    heading_path: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    contextual_text: Mapped[str] = mapped_column(Text, nullable=False)
    bbox_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(DEFAULT_EMBEDDING_DIM))
    tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(heading_path, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(content, '')), 'B')",
            persisted=True,
        ),
        nullable=False,
    )

    page: Mapped["Page"] = relationship(back_populates="chunks")


class VisualAsset(TimestampMixin, Base):
    """Diagram, chart, figure, or equation crop preserved with optional text/LaTeX metadata."""

    __tablename__ = "visual_assets"
    __table_args__ = (
        UniqueConstraint("page_id", "asset_index", name="uq_page_asset_idx"),
        Index("ix_visual_assets_subject_doc", "subject_id", "document_id"),
        Index(
            "ix_visual_assets_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_visual_assets_tsv_gin", "tsv", postgresql_using="gin"),
        Index(
            "ix_visual_assets_desc_trgm",
            "description",
            postgresql_using="gin",
            postgresql_ops={"description": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    page_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pages.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    asset_index: Mapped[int] = mapped_column(Integer, nullable=False)
    asset_type: Mapped[str] = mapped_column(String(64), default="image", nullable=False)
    title: Mapped[str | None] = mapped_column(String(512))
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    extracted_latex: Mapped[str | None] = mapped_column(Text)
    image_storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    bbox_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    confidence: Mapped[str] = mapped_column(String(32), default="unverified", nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(DEFAULT_EMBEDDING_DIM))
    tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(description, '')), 'B') || "
            "setweight(to_tsvector('english', coalesce(extracted_latex, '')), 'C')",
            persisted=True,
        ),
        nullable=False,
    )

    page: Mapped["Page"] = relationship(back_populates="visual_assets")


class StructuredTable(TimestampMixin, Base):
    """Structured table extracted from a slide or document page."""

    __tablename__ = "structured_tables"
    __table_args__ = (
        UniqueConstraint("page_id", "table_index", name="uq_page_table_idx"),
        Index("ix_structured_tables_subject_doc", "subject_id", "document_id"),
        Index(
            "ix_structured_tables_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_structured_tables_tsv_gin", "tsv", postgresql_using="gin"),
        Index(
            "ix_structured_tables_md_trgm",
            "markdown_table",
            postgresql_using="gin",
            postgresql_ops={"markdown_table": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    page_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pages.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    table_index: Mapped[int] = mapped_column(Integer, nullable=False)
    caption: Mapped[str | None] = mapped_column(String(512))
    headers_json: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    rows_json: Mapped[list[list[str]]] = mapped_column(JSONB, default=list, nullable=False)
    markdown_table: Mapped[str] = mapped_column(Text, default="", nullable=False)
    summary_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(DEFAULT_EMBEDDING_DIM))
    tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(caption, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(summary_text, '')), 'B') || "
            "setweight(to_tsvector('english', coalesce(markdown_table, '')), 'C')",
            persisted=True,
        ),
        nullable=False,
    )

    page: Mapped["Page"] = relationship(back_populates="tables")


class IngestionJob(TimestampMixin, Base):
    """Audit trail and status tracking for asynchronous document ingestion runs."""

    __tablename__ = "ingestion_jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    stage: Mapped[str] = mapped_column(String(64), default="pending", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stats_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    document: Mapped["Document"] = relationship(back_populates="ingestion_jobs")

    @property
    def progress_pct(self) -> int:
        """Estimated completion at the current ingestion stage (not persisted)."""
        if self.status == "completed" or self.stage == "done":
            return 100
        if self.status != "running":
            return 0
        return {"queued": 5, "pending": 5, "parsing": 25, "embedding": 75}.get(
            self.stage, 10
        )


class User(TimestampMixin, Base):
    """Admin, faculty, or student account with academic affiliation."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="student", nullable=False)
    university: Mapped[str | None] = mapped_column(String(128))
    program: Mapped[str | None] = mapped_column(String(128))
    current_semester: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )

    enrollments: Mapped[list["Enrollment"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    memberships: Mapped[list["WorkspaceMembership"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    instructed_subjects: Mapped[list["SubjectInstructor"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class SubjectInstructor(TimestampMixin, Base):
    """Maps approved faculty/teacher users to subjects they manage in a workspace."""

    __tablename__ = "subject_instructors"
    __table_args__ = (
        UniqueConstraint("subject_id", "user_id", name="uq_subject_instructor"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    subject: Mapped["Subject"] = relationship(back_populates="instructors")
    user: Mapped["User"] = relationship(back_populates="instructed_subjects")


class SemesterCourse(TimestampMixin, Base):
    """Curriculum mapping assigning core and elective subjects to program semesters."""

    __tablename__ = "semester_courses"
    __table_args__ = (
        UniqueConstraint(
            "university",
            "program",
            "semester",
            "subject_id",
            name="uq_semester_course_offering",
        ),
        Index("ix_semester_courses_lookup", "university", "program", "semester"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE")
    )
    university: Mapped[str] = mapped_column(String(128), nullable=False)
    program: Mapped[str | None] = mapped_column(String(128), nullable=True)
    semester: Mapped[int | None] = mapped_column(Integer, nullable=True)
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    is_elective: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    elective_group: Mapped[str | None] = mapped_column(String(128))

    subject: Mapped["Subject"] = relationship(back_populates="offerings")


class Enrollment(TimestampMixin, Base):
    """Explicit student-to-subject authorization record."""

    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("user_id", "subject_id", name="uq_user_subject_enrollment"),
        Index("ix_enrollments_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    role_in_course: Mapped[str] = mapped_column(String(32), default="student", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)

    user: Mapped["User"] = relationship(back_populates="enrollments")
    subject: Mapped["Subject"] = relationship(back_populates="enrollments")


class OAuthClient(TimestampMixin, Base):
    """Registered OAuth 2.1 client (Dynamic Client Registration)."""

    __tablename__ = "oauth_clients"

    client_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    client_secret_hash: Mapped[str | None] = mapped_column(String(128))
    client_info_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class OAuthCode(TimestampMixin, Base):
    """Short-lived PKCE authorization code bound to an authenticated user."""

    __tablename__ = "oauth_codes"

    code: Mapped[str] = mapped_column(String(128), primary_key=True)
    client_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("oauth_clients.client_id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    code_challenge: Mapped[str] = mapped_column(String(255), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(Text, nullable=False)
    scopes_json: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    authorized_workspace_ids_json: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    resource: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )


class OAuthToken(TimestampMixin, Base):
    """Hashed OAuth 2.1 access and refresh tokens linked to a user."""

    __tablename__ = "oauth_tokens"

    token_hash: Mapped[str] = mapped_column(String(128), primary_key=True)
    refresh_token_hash: Mapped[str | None] = mapped_column(String(128), unique=True)
    client_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("oauth_clients.client_id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    scopes_json: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    authorized_workspace_ids_json: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    resource: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )


class StudyGroup(TimestampMixin, Base):
    """Collaborative study group living inside users' Personal Accounts (no workspace switch)."""

    __tablename__ = "study_groups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    is_discoverable: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    require_publish_approval: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )

    members: Mapped[list["StudyGroupMember"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )
    items: Mapped[list["StudyGroupItem"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )
    invites: Mapped[list["StudyGroupInvite"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )


class StudyGroupMember(TimestampMixin, Base):
    """Membership in a Personal Study Group ('owner' or 'member')."""

    __tablename__ = "study_group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_study_group_member"),
        Index("ix_study_group_members_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), default="member", nullable=False)

    group: Mapped["StudyGroup"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship()


class StudyGroupItem(TimestampMixin, Base):
    """Reference to a Personal Workspace document shared into a Study Group (zero duplication)."""

    __tablename__ = "study_group_items"
    __table_args__ = (
        UniqueConstraint("group_id", "document_id", name="uq_study_group_item_doc"),
        Index("ix_study_group_items_group", "group_id", "is_approved"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    shared_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    is_approved: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )

    group: Mapped["StudyGroup"] = relationship(back_populates="items")
    subject: Mapped["Subject"] = relationship()
    document: Mapped["Document"] = relationship()
    shared_by: Mapped["User"] = relationship()


class StudyGroupInvite(TimestampMixin, Base):
    """24-hour rotating invite code for a Study Group."""

    __tablename__ = "study_group_invites"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    group: Mapped["StudyGroup"] = relationship(back_populates="invites")


class StudyGroupJoinRequest(TimestampMixin, Base):
    """Join request for private discoverable Study Groups."""

    __tablename__ = "study_group_join_requests"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_study_group_join_req"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
