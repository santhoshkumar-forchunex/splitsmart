"""Payment confirmation: settlements get a status and who recorded / decided them.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

AUTOINC = {"sqlite_autoincrement": True}  # batch mode rebuilds tables; keep AUTOINCREMENT


def upgrade() -> None:
    # Payments recorded before this upgrade were already counted, so they stay "confirmed".
    with op.batch_alter_table("settlements", table_kwargs=AUTOINC) as batch:
        batch.add_column(sa.Column("status", sa.String(10), nullable=False, server_default="confirmed"))
        batch.add_column(sa.Column("created_by_user_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("decided_by_user_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_settlements_created_by", "users", ["created_by_user_id"], ["id"])
        batch.create_foreign_key("fk_settlements_decided_by", "users", ["decided_by_user_id"], ["id"])
        batch.create_check_constraint("ck_settlement_status", "status IN ('pending','confirmed','rejected')")


def downgrade() -> None:
    with op.batch_alter_table("settlements", table_kwargs=AUTOINC) as batch:
        batch.drop_constraint("ck_settlement_status", type_="check")
        batch.drop_constraint("fk_settlements_decided_by", type_="foreignkey")
        batch.drop_constraint("fk_settlements_created_by", type_="foreignkey")
        batch.drop_column("decided_at")
        batch.drop_column("decided_by_user_id")
        batch.drop_column("created_by_user_id")
        batch.drop_column("status")
