"""Add server defaults for timestamps on Study Group tables.

Revision ID: 0008_group_timestamp_defaults
Revises: 0007_personal_study_groups
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_group_timestamp_defaults"
down_revision: str | Sequence[str] | None = "0007_personal_study_groups"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_TABLES = (
    "study_groups",
    "study_group_members",
    "study_group_items",
    "study_group_invites",
    "study_group_join_requests",
    "workspace_join_requests",
)


def upgrade() -> None:
    for table in _TABLES:
        for column in ("created_at", "updated_at"):
            op.alter_column(
                table,
                column,
                existing_type=sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            )


def downgrade() -> None:
    for table in reversed(_TABLES):
        for column in ("updated_at", "created_at"):
            op.alter_column(
                table,
                column,
                existing_type=sa.DateTime(timezone=True),
                nullable=False,
                server_default=None,
            )
