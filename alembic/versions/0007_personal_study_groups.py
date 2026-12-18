"""Move Study Groups into Personal-Account native tables (zero workspace switching).

Revision ID: 0007_personal_study_groups
Revises: 0006_group_discovery
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_personal_study_groups"
down_revision: str | Sequence[str] | None = "0006_group_discovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "study_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slug", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "is_discoverable", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "require_publish_approval",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )

    op.create_table(
        "study_group_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="member"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["study_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "user_id", name="uq_study_group_member"),
    )
    op.create_index("ix_study_group_members_user", "study_group_members", ["user_id"])

    op.create_table(
        "study_group_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("shared_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["study_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shared_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "document_id", name="uq_study_group_item_doc"),
    )
    op.create_index(
        "ix_study_group_items_group", "study_group_items", ["group_id", "is_approved"]
    )

    op.create_table(
        "study_group_invites",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["study_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "study_group_join_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["study_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "user_id", name="uq_study_group_join_req"),
    )

    # Migrate any existing kind='group' workspaces into study_groups and deactivate old rows
    op.execute(
        """
        INSERT INTO study_groups (
            id, slug, name, owner_user_id, is_discoverable, is_public,
            require_publish_approval, is_active, created_at, updated_at
        )
        SELECT id, slug, name, owner_user_id, is_discoverable, is_public,
               require_publish_approval, is_active, created_at, updated_at
        FROM workspaces
        WHERE kind = 'group' AND owner_user_id IS NOT NULL
        ON CONFLICT (id) DO NOTHING;

        INSERT INTO study_group_members (id, group_id, user_id, role, created_at, updated_at)
        SELECT wm.id, wm.workspace_id, wm.user_id,
               CASE WHEN wm.role = 'owner' THEN 'owner' ELSE 'member' END,
               wm.created_at, wm.updated_at
        FROM workspace_memberships wm
        JOIN study_groups sg ON sg.id = wm.workspace_id
        WHERE wm.status = 'active'
        ON CONFLICT DO NOTHING;

        INSERT INTO study_group_invites (
            id, group_id, code, expires_at, used_count, is_active,
            created_by_user_id, created_at, updated_at
        )
        SELECT wi.id, wi.workspace_id, wi.code,
               COALESCE(wi.expires_at, wi.created_at + INTERVAL '24 hours'),
               wi.used_count, wi.is_active, wi.created_by_user_id,
               wi.created_at, wi.updated_at
        FROM workspace_invite_codes wi
        JOIN study_groups sg ON sg.id = wi.workspace_id
        ON CONFLICT DO NOTHING;

        UPDATE workspaces SET is_active = false WHERE kind = 'group';
        """
    )


def downgrade() -> None:
    op.drop_table("study_group_join_requests")
    op.drop_table("study_group_invites")
    op.drop_index("ix_study_group_items_group", table_name="study_group_items")
    op.drop_table("study_group_items")
    op.drop_index("ix_study_group_members_user", table_name="study_group_members")
    op.drop_table("study_group_members")
    op.drop_table("study_groups")
