"""Personal workspace, document versioning, OAuth 2.1, and rate-limit schema.

Revision ID: 0002_personal_workspace_and_oauth
Revises: 0001_initial_schema
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_personal_workspace_and_oauth"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="personal"),
        sa.Column("university", sa.String(length=128), nullable=True),
        sa.Column("program", sa.String(length=128), nullable=True),
        sa.Column("current_semester", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )

    op.create_table(
        "workspaces",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slug", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default="personal"),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("max_storage_bytes", sa.BigInteger(), server_default=sa.text("104857600"), nullable=False),
        sa.Column("max_documents", sa.Integer(), server_default=sa.text("25"), nullable=False),
        sa.Column("max_pages", sa.Integer(), server_default=sa.text("1000"), nullable=False),
        sa.Column("reserved_storage_bytes", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("reserved_document_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], name=op.f("fk_workspaces_owner_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
        sa.UniqueConstraint("slug", name=op.f("uq_workspaces_slug")),
    )

    op.create_table(
        "workspace_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="owner"),
        sa.Column("program", sa.String(length=128), nullable=True),
        sa.Column("current_semester", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_workspace_memberships_user_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name=op.f("fk_workspace_memberships_workspace_id_workspaces"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspace_memberships")),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user_membership"),
    )
    op.create_index("ix_workspace_memberships_user", "workspace_memberships", ["user_id", "status"])

    op.create_table(
        "rate_limit_buckets",
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key_hash", name=op.f("pk_rate_limit_buckets")),
    )

    op.add_column("subjects", sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("subjects", sa.Column("university", sa.String(length=128), server_default="Default", nullable=False))
    op.drop_constraint("uq_subjects_code", "subjects", type_="unique")
    op.create_unique_constraint("uq_subject_workspace_code", "subjects", ["workspace_id", "code"])
    op.create_index("ix_subjects_workspace", "subjects", ["workspace_id"])
    op.create_foreign_key(op.f("fk_subjects_workspace_id_workspaces"), "subjects", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")

    op.add_column("documents", sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("documents", sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("documents", sa.Column("version_group_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("documents", sa.Column("version_number", sa.Integer(), server_default=sa.text("1"), nullable=False))
    op.add_column("documents", sa.Column("previous_version_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("documents", sa.Column("file_size_bytes", sa.BigInteger(), server_default=sa.text("0"), nullable=False))
    op.add_column("documents", sa.Column("is_published", sa.Boolean(), server_default=sa.text("true"), nullable=False))
    op.create_index("ix_documents_version_group", "documents", ["version_group_id", "version_number"])
    op.create_index("ix_documents_workspace", "documents", ["workspace_id"])
    op.create_index("ix_documents_uploaded_by", "documents", ["uploaded_by_user_id"])
    op.create_foreign_key(op.f("fk_documents_workspace_id_workspaces"), "documents", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key(op.f("fk_documents_uploaded_by_user_id_users"), "documents", "users", ["uploaded_by_user_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key(op.f("fk_documents_previous_version_id_documents"), "documents", "documents", ["previous_version_id"], ["id"], ondelete="SET NULL")

    op.create_table(
        "oauth_clients",
        sa.Column("client_id", sa.String(length=128), nullable=False),
        sa.Column("client_secret_hash", sa.String(length=128), nullable=True),
        sa.Column("client_info_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("client_id", name=op.f("pk_oauth_clients")),
    )

    op.create_table(
        "oauth_codes",
        sa.Column("code", sa.String(length=128), nullable=False),
        sa.Column("client_id", sa.String(length=128), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code_challenge", sa.String(length=255), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("scopes_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("authorized_workspace_ids_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["oauth_clients.client_id"], name=op.f("fk_oauth_codes_client_id_oauth_clients"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_oauth_codes_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_oauth_codes")),
    )

    op.create_table(
        "oauth_tokens",
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=True),
        sa.Column("client_id", sa.String(length=128), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scopes_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("authorized_workspace_ids_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["oauth_clients.client_id"], name=op.f("fk_oauth_tokens_client_id_oauth_clients"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_oauth_tokens_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_oauth_tokens")),
        sa.UniqueConstraint("refresh_token_hash", name=op.f("uq_oauth_tokens_refresh_token_hash")),
    )


def downgrade() -> None:
    op.drop_table("oauth_tokens")
    op.drop_table("oauth_codes")
    op.drop_table("oauth_clients")
    op.drop_constraint(op.f("fk_documents_previous_version_id_documents"), "documents", type_="foreignkey")
    op.drop_constraint(op.f("fk_documents_uploaded_by_user_id_users"), "documents", type_="foreignkey")
    op.drop_constraint(op.f("fk_documents_workspace_id_workspaces"), "documents", type_="foreignkey")
    op.drop_index("ix_documents_uploaded_by", table_name="documents")
    op.drop_index("ix_documents_workspace", table_name="documents")
    op.drop_index("ix_documents_version_group", table_name="documents")
    op.drop_column("documents", "is_published")
    op.drop_column("documents", "file_size_bytes")
    op.drop_column("documents", "previous_version_id")
    op.drop_column("documents", "version_number")
    op.drop_column("documents", "version_group_id")
    op.drop_column("documents", "uploaded_by_user_id")
    op.drop_column("documents", "workspace_id")
    op.drop_constraint(op.f("fk_subjects_workspace_id_workspaces"), "subjects", type_="foreignkey")
    op.drop_index("ix_subjects_workspace", table_name="subjects")
    op.drop_constraint("uq_subject_workspace_code", "subjects", type_="unique")
    op.create_unique_constraint("uq_subjects_code", "subjects", ["code"])
    op.drop_column("subjects", "university")
    op.drop_column("subjects", "workspace_id")
    op.drop_table("rate_limit_buckets")
    op.drop_index("ix_workspace_memberships_user", table_name="workspace_memberships")
    op.drop_table("workspace_memberships")
    op.drop_table("workspaces")
    op.drop_table("users")
