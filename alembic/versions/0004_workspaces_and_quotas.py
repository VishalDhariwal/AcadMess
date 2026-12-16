"""Add multi-tenant workspaces, memberships, invite codes, instructors, and quotas.

Revision ID: 0004_workspaces_and_quotas
Revises: 0003_document_versioning
Create Date: 2026-12-16
"""

import re
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_workspaces_and_quotas"
down_revision: str | Sequence[str] | None = "0003_document_versioning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _slugify(name: str, used: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "workspace"
    slug = base[:110]
    suffix = 2
    while slug in used:
        slug = f"{base[:100]}-{suffix}"
        suffix += 1
    used.add(slug)
    return slug


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(length=128), nullable=False, unique=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "max_storage_bytes",
            sa.BigInteger(),
            server_default="104857600",
            nullable=False,
        ),
        sa.Column("max_documents", sa.Integer(), server_default="25", nullable=False),
        sa.Column("max_pages", sa.Integer(), server_default="1000", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="SET NULL"),
    )

    op.create_table(
        "workspace_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("program", sa.String(length=128), nullable=True),
        sa.Column("current_semester", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user_membership"),
    )
    op.create_index(
        "ix_workspace_memberships_user",
        "workspace_memberships",
        ["user_id", "status"],
    )

    op.create_table(
        "workspace_invite_codes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False, unique=True),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("program", sa.String(length=128), nullable=False),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        sa.Column("used_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )

    op.create_table(
        "subject_instructors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("subject_id", "user_id", name="uq_subject_instructor"),
    )

    op.add_column(
        "subjects",
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("file_size_bytes", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.add_column(
        "semester_courses",
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "oauth_codes",
        sa.Column(
            "authorized_workspace_ids_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "oauth_tokens",
        sa.Column(
            "authorized_workspace_ids_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )

    # Backfill existing university records into university workspaces.
    conn = op.get_bind()
    uni_names: set[str] = set()
    for query in (
        "SELECT DISTINCT university FROM subjects WHERE university IS NOT NULL",
        "SELECT DISTINCT university FROM semester_courses WHERE university IS NOT NULL",
        "SELECT DISTINCT university FROM users WHERE university IS NOT NULL",
    ):
        for row in conn.execute(sa.text(query)).fetchall():
            if row[0] and str(row[0]).strip():
                uni_names.add(str(row[0]).strip())

    used_slugs: set[str] = set()
    uni_to_ws: dict[str, uuid.UUID] = {}
    for uni in sorted(uni_names):
        ws_id = uuid.uuid4()
        slug = _slugify(uni, used_slugs)
        conn.execute(
            sa.text(
                "INSERT INTO workspaces "
                "(id, slug, name, kind, max_storage_bytes, max_documents, max_pages, is_active) "
                "VALUES (:id, :slug, :name, 'university', 10737418240, 2000, 100000, true)"
            ),
            {"id": ws_id, "slug": slug, "name": uni},
        )
        uni_to_ws[uni] = ws_id

    for uni, ws_id in uni_to_ws.items():
        conn.execute(
            sa.text("UPDATE subjects SET workspace_id = :ws WHERE university = :uni"),
            {"ws": ws_id, "uni": uni},
        )
        conn.execute(
            sa.text("UPDATE semester_courses SET workspace_id = :ws WHERE university = :uni"),
            {"ws": ws_id, "uni": uni},
        )

    conn.execute(
        sa.text(
            "UPDATE documents SET workspace_id = s.workspace_id "
            "FROM subjects s WHERE documents.subject_id = s.id"
        )
    )

    users = conn.execute(
        sa.text("SELECT id, role, university, program, current_semester FROM users")
    ).fetchall()
    for user_id, role, uni, program, current_semester in users:
        target_ws = uni_to_ws.get((uni or "").strip()) if uni else None
        if target_ws is not None:
            conn.execute(
                sa.text(
                    "INSERT INTO workspace_memberships "
                    "(id, workspace_id, user_id, role, program, current_semester, status) "
                    "VALUES (:id, :ws, :uid, :role, :prog, :sem, 'active') "
                    "ON CONFLICT (workspace_id, user_id) DO NOTHING"
                ),
                {
                    "id": uuid.uuid4(),
                    "ws": target_ws,
                    "uid": user_id,
                    "role": role or "student",
                    "prog": program,
                    "sem": current_semester,
                },
            )

    op.create_foreign_key(
        "fk_subjects_workspace",
        "subjects",
        "workspaces",
        ["workspace_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_documents_workspace",
        "documents",
        "workspaces",
        ["workspace_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_semester_courses_workspace",
        "semester_courses",
        "workspaces",
        ["workspace_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint("uq_subject_uni_code", "subjects", type_="unique")
    op.create_unique_constraint(
        "uq_subject_workspace_code", "subjects", ["workspace_id", "code"]
    )
    op.create_index("ix_subjects_workspace", "subjects", ["workspace_id"])
    op.create_index("ix_documents_workspace", "documents", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_documents_workspace", table_name="documents")
    op.drop_index("ix_subjects_workspace", table_name="subjects")
    op.drop_constraint("uq_subject_workspace_code", "subjects", type_="unique")
    op.create_unique_constraint("uq_subject_uni_code", "subjects", ["university", "code"])
    op.drop_constraint("fk_semester_courses_workspace", "semester_courses", type_="foreignkey")
    op.drop_constraint("fk_documents_workspace", "documents", type_="foreignkey")
    op.drop_constraint("fk_subjects_workspace", "subjects", type_="foreignkey")

    op.drop_column("oauth_tokens", "authorized_workspace_ids_json")
    op.drop_column("oauth_codes", "authorized_workspace_ids_json")
    op.drop_column("semester_courses", "workspace_id")
    op.drop_column("documents", "file_size_bytes")
    op.drop_column("documents", "workspace_id")
    op.drop_column("subjects", "workspace_id")

    op.drop_table("subject_instructors")
    op.drop_table("workspace_invite_codes")
    op.drop_index("ix_workspace_memberships_user", table_name="workspace_memberships")
    op.drop_table("workspace_memberships")
    op.drop_table("workspaces")
