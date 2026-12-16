"""Add document version_group_id, version_number, and previous_version_id columns.

Revision ID: 0003_document_versioning
Revises: 0002_org_auth_and_scoping
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_document_versioning"
down_revision: str | Sequence[str] | None = "0002_org_auth_and_scoping"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("version_group_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("version_number", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "documents",
        sa.Column("previous_version_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute("UPDATE documents SET version_group_id = id WHERE version_group_id IS NULL")
    op.create_foreign_key(
        "fk_documents_previous_version",
        "documents",
        "documents",
        ["previous_version_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_documents_version_group",
        "documents",
        ["version_group_id", "version_number"],
    )


def downgrade() -> None:
    op.drop_index("ix_documents_version_group", table_name="documents")
    op.drop_constraint("fk_documents_previous_version", "documents", type_="foreignkey")
    op.drop_column("documents", "previous_version_id")
    op.drop_column("documents", "version_number")
    op.drop_column("documents", "version_group_id")
