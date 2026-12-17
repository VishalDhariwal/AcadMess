"""Add study group support: Document.uploaded_by_user_id and nullable group invite fields.

Revision ID: 0005_study_groups
Revises: 0004_workspaces_and_quotas
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_study_groups"
down_revision: str | Sequence[str] | None = "0004_workspaces_and_quotas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_documents_uploaded_by",
        "documents",
        "users",
        ["uploaded_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_documents_uploaded_by", "documents", ["uploaded_by_user_id"])

    op.alter_column(
        "workspace_invite_codes",
        "program",
        existing_type=sa.String(length=128),
        nullable=True,
    )
    op.alter_column(
        "workspace_invite_codes",
        "semester",
        existing_type=sa.Integer(),
        nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "workspace_invite_codes",
        "semester",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.alter_column(
        "workspace_invite_codes",
        "program",
        existing_type=sa.String(length=128),
        nullable=False,
    )
    op.drop_index("ix_documents_uploaded_by", table_name="documents")
    op.drop_constraint("fk_documents_uploaded_by", "documents", type_="foreignkey")
    op.drop_column("documents", "uploaded_by_user_id")
