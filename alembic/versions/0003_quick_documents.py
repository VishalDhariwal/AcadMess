"""Add quick_documents and quick_pages tables for no-RAG Quick Upload.

Revision ID: 0003_quick_documents
Revises: 0002_personal_oauth
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_quick_documents"
down_revision: str | Sequence[str] | None = "0002_personal_oauth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "quick_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("source_filename", sa.String(length=512), nullable=False),
        sa.Column("source_mime_type", sa.String(length=128), nullable=False),
        sa.Column("file_ext", sa.String(length=16), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("source_storage_key", sa.String(length=1024), nullable=False),
        sa.Column("total_pages", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("ingestion_status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_quick_documents_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["users.id"],
            name=op.f("fk_quick_documents_uploaded_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quick_documents")),
    )
    op.create_index("ix_quick_documents_workspace", "quick_documents", ["workspace_id"])
    op.create_index("ix_quick_documents_uploaded_by", "quick_documents", ["uploaded_by_user_id"])
    op.create_index("ix_quick_documents_sha", "quick_documents", ["workspace_id", "file_sha256"])

    op.create_table(
        "quick_pages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quick_document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=512), nullable=True),
        sa.Column("raw_text", sa.Text(), server_default="", nullable=False),
        sa.Column("clean_markdown", sa.Text(), server_default="", nullable=False),
        sa.Column("rendered_image_key", sa.String(length=1024), nullable=True),
        sa.Column("has_visuals", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("has_tables", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("has_equations", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["quick_document_id"],
            ["quick_documents.id"],
            name=op.f("fk_quick_pages_quick_document_id_quick_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quick_pages")),
        sa.UniqueConstraint("quick_document_id", "page_number", name="uq_quick_doc_page_num"),
    )


def downgrade() -> None:
    op.drop_table("quick_pages")
    op.drop_index("ix_quick_documents_sha", table_name="quick_documents")
    op.drop_index("ix_quick_documents_uploaded_by", table_name="quick_documents")
    op.drop_index("ix_quick_documents_workspace", table_name="quick_documents")
    op.drop_table("quick_documents")
