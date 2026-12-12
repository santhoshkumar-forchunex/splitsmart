"""Accounts and per-group access: users, sessions, group_access, invite codes, member links.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12
"""

import secrets

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

AUTOINC = {"sqlite_autoincrement": True}  # batch mode rebuilds tables; keep AUTOINCREMENT
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _invite_code() -> str:
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(10))


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table(
        "sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sessions_token_hash", "sessions", ["token_hash"], unique=True)
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_table(
        "group_access",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("group_id", "user_id", name="uq_access_group_user"),
        sa.CheckConstraint("role IN ('owner','member')", name="ck_access_role"),
    )
    op.create_index("ix_group_access_user_id", "group_access", ["user_id"])

    # Invite codes: add nullable, fill every existing group, then make it required and unique.
    with op.batch_alter_table("groups", table_kwargs=AUTOINC) as batch:
        batch.add_column(sa.Column("invite_code", sa.String(16), nullable=True))
    conn = op.get_bind()
    for (group_id,) in conn.execute(sa.text("SELECT id FROM groups")).fetchall():
        conn.execute(sa.text("UPDATE groups SET invite_code = :c WHERE id = :i"), {"c": _invite_code(), "i": group_id})
    with op.batch_alter_table("groups", table_kwargs=AUTOINC) as batch:
        batch.alter_column("invite_code", existing_type=sa.String(16), nullable=False)
        batch.create_index("ix_groups_invite_code", ["invite_code"], unique=True)

    with op.batch_alter_table("members", table_kwargs=AUTOINC) as batch:
        batch.add_column(sa.Column("user_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_members_user_id", "users", ["user_id"], ["id"])
        batch.create_unique_constraint("uq_member_user", ["group_id", "user_id"])

    with op.batch_alter_table("expenses", table_kwargs=AUTOINC) as batch:
        batch.add_column(sa.Column("created_by_user_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_expenses_created_by", "users", ["created_by_user_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("expenses", table_kwargs=AUTOINC) as batch:
        batch.drop_constraint("fk_expenses_created_by", type_="foreignkey")
        batch.drop_column("created_by_user_id")
    with op.batch_alter_table("members", table_kwargs=AUTOINC) as batch:
        batch.drop_constraint("uq_member_user", type_="unique")
        batch.drop_constraint("fk_members_user_id", type_="foreignkey")
        batch.drop_column("user_id")
    with op.batch_alter_table("groups", table_kwargs=AUTOINC) as batch:
        batch.drop_index("ix_groups_invite_code")
        batch.drop_column("invite_code")
    op.drop_table("group_access")
    op.drop_table("sessions")
    op.drop_table("users")
