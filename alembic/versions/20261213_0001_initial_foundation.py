"""1-bosqich (Poydevor): tashkilot, foydalanuvchilar, guruhlar, kolleksiyalar, audit log

Revision ID: 0001
Revises:
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
user_role = sa.Enum("admin", "analyst", "viewer", name="user_role")
user_locale = sa.Enum("uz", "ru", "en", name="user_locale")
collection_level = sa.Enum("view", "edit", name="collection_level")


def _base_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "organizations",
        *_base_columns(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("settings", JSONType, nullable=False),
    )

    op.create_table(
        "users",
        *_base_columns(),
        sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("role", user_role, nullable=False),
        sa.Column("locale", user_locale, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("token_version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_index(op.f("ix_users_org_id"), "users", ["org_id"])

    op.create_table(
        "groups",
        *_base_columns(),
        sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.UniqueConstraint("org_id", "name", name=op.f("uq_groups_org_id")),
    )
    op.create_index(op.f("ix_groups_org_id"), "groups", ["org_id"])

    op.create_table(
        "group_members",
        *_base_columns(),
        sa.Column("group_id", sa.Uuid(), sa.ForeignKey("groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("group_id", "user_id", name=op.f("uq_group_members_group_id")),
    )
    op.create_index(op.f("ix_group_members_group_id"), "group_members", ["group_id"])
    op.create_index(op.f("ix_group_members_user_id"), "group_members", ["user_id"])

    op.create_table(
        "collections",
        *_base_columns(),
        sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("collections.id", ondelete="CASCADE"), nullable=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_personal", sa.Boolean(), nullable=False),
    )
    op.create_index(op.f("ix_collections_org_id"), "collections", ["org_id"])
    op.create_index(op.f("ix_collections_parent_id"), "collections", ["parent_id"])

    op.create_table(
        "collection_permissions",
        *_base_columns(),
        sa.Column("collection_id", sa.Uuid(), sa.ForeignKey("collections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("group_id", sa.Uuid(), sa.ForeignKey("groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("level", collection_level, nullable=False),
        sa.UniqueConstraint("collection_id", "group_id", name=op.f("uq_collection_permissions_collection_id")),
    )
    op.create_index(op.f("ix_collection_permissions_collection_id"), "collection_permissions", ["collection_id"])
    op.create_index(op.f("ix_collection_permissions_group_id"), "collection_permissions", ["group_id"])

    op.create_table(
        "audit_log",
        *_base_columns(),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(100), nullable=True),
        sa.Column("entity_id", sa.String(100), nullable=True),
        sa.Column("details", JSONType, nullable=False),
        sa.Column("ip", sa.String(45), nullable=True),
    )
    op.create_index(op.f("ix_audit_log_user_id"), "audit_log", ["user_id"])
    op.create_index("ix_audit_log_created_at", "audit_log", ["created_at"])


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_table("collection_permissions")
    op.drop_table("collections")
    op.drop_table("group_members")
    op.drop_table("groups")
    op.drop_table("users")
    op.drop_table("organizations")
    bind = op.get_bind()
    for enum in (collection_level, user_locale, user_role):
        enum.drop(bind, checkfirst=True)
