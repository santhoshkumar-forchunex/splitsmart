"""Level 1 schema: groups, members, expenses, expense shares, settlements.

Revision ID: 0001
Revises:
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "groups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(50), nullable=False),
        sa.UniqueConstraint("group_id", "name", name="uq_member_name"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_members_group_id", "members", ["group_id"])
    op.create_table(
        "expenses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("payer_id", sa.Integer(), sa.ForeignKey("members.id"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("category", sa.String(10), nullable=False),
        sa.Column("split_type", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_cents > 0", name="ck_expense_amount_positive"),
        sa.CheckConstraint("category IN ('food','travel','stay','fun','other')", name="ck_expense_category"),
        sa.CheckConstraint("split_type IN ('equal','exact','percent')", name="ck_expense_split"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_expenses_group_id", "expenses", ["group_id"])
    op.create_table(
        "expense_shares",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("expense_id", sa.Integer(), sa.ForeignKey("expenses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("members.id"), nullable=False),
        sa.Column("share_cents", sa.Integer(), nullable=False),
        sa.Column("percent_bp", sa.Integer(), nullable=True),
        sa.UniqueConstraint("expense_id", "member_id", name="uq_share_member"),
        sa.CheckConstraint("share_cents >= 0", name="ck_share_non_negative"),
    )
    op.create_index("ix_expense_shares_expense_id", "expense_shares", ["expense_id"])
    op.create_table(
        "settlements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_member_id", sa.Integer(), sa.ForeignKey("members.id"), nullable=False),
        sa.Column("to_member_id", sa.Integer(), sa.ForeignKey("members.id"), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("note", sa.String(200), nullable=False),
        sa.CheckConstraint("amount_cents > 0", name="ck_settlement_amount_positive"),
        sa.CheckConstraint("from_member_id <> to_member_id", name="ck_settlement_distinct"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_settlements_group_id", "settlements", ["group_id"])


def downgrade() -> None:
    for table in ("settlements", "expense_shares", "expenses", "members", "groups"):
        op.drop_table(table)
