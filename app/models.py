"""SQLAlchemy models. All money is stored as integer cents, percentages as basis points."""

import secrets
from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

CATEGORIES = ("food", "travel", "stay", "fun", "other")
SPLIT_TYPES = ("equal", "exact", "percent")
ROLES = ("owner", "member")
PAYMENT_STATUSES = ("pending", "confirmed", "rejected")
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I: easy to read aloud


def _utcnow() -> datetime:
    return datetime.now(UTC)


def new_invite_code() -> str:
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(10))


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(50))
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AuthSession(Base):
    """A login session. Only the SHA-256 of the token is stored."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(lazy="joined")


class GroupAccess(Base):
    """Which user may open which group, and with which role."""

    __tablename__ = "group_access"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_access_group_user"),
        CheckConstraint("role IN ('owner','member')", name="ck_access_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    group: Mapped["Group"] = relationship(back_populates="access")
    user: Mapped[User] = relationship()


class Group(Base):
    __tablename__ = "groups"
    __table_args__ = {"sqlite_autoincrement": True}  # never reuse ids of deleted rows

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    currency: Mapped[str] = mapped_column(String(3))
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    invite_code: Mapped[str] = mapped_column(String(16), unique=True, index=True, default=new_invite_code)

    # Order matters for deletes: settlements and expenses reference members.
    # lazy="selectin" loads each collection in one query (no N+1 per expense).
    settlements: Mapped[list["Settlement"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", lazy="selectin", order_by="Settlement.id"
    )
    expenses: Mapped[list["Expense"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", lazy="selectin", order_by="Expense.id"
    )
    members: Mapped[list["Member"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", lazy="selectin", order_by="Member.id"
    )
    access: Mapped[list[GroupAccess]] = relationship(
        back_populates="group", cascade="all, delete-orphan", lazy="selectin", order_by="GroupAccess.id"
    )


class Member(Base):
    __tablename__ = "members"
    __table_args__ = (
        UniqueConstraint("group_id", "name", name="uq_member_name"),
        UniqueConstraint("group_id", "user_id", name="uq_member_user"),  # one member per user per group
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    # The account of the person this member is ("This is me"); None for friends without an account.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", name="fk_members_user_id"), nullable=True)

    group: Mapped[Group] = relationship(back_populates="members")


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="ck_expense_amount_positive"),
        CheckConstraint("category IN ('food','travel','stay','fun','other')", name="ck_expense_category"),
        CheckConstraint("split_type IN ('equal','exact','percent')", name="ck_expense_split"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(String(200))
    amount_cents: Mapped[int] = mapped_column(Integer)
    payer_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    date: Mapped[date] = mapped_column(Date)
    category: Mapped[str] = mapped_column(String(10))
    split_type: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_expenses_created_by"), nullable=True
    )

    group: Mapped[Group] = relationship(back_populates="expenses")
    payer: Mapped[Member] = relationship()
    shares: Mapped[list["ExpenseShare"]] = relationship(
        back_populates="expense", cascade="all, delete-orphan", lazy="selectin", order_by="ExpenseShare.member_id"
    )


class ExpenseShare(Base):
    __tablename__ = "expense_shares"
    __table_args__ = (
        UniqueConstraint("expense_id", "member_id", name="uq_share_member"),
        CheckConstraint("share_cents >= 0", name="ck_share_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("expenses.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    share_cents: Mapped[int] = mapped_column(Integer)
    percent_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)

    expense: Mapped[Expense] = relationship(back_populates="shares")
    member: Mapped[Member] = relationship()


class Settlement(Base):
    __tablename__ = "settlements"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="ck_settlement_amount_positive"),
        CheckConstraint("from_member_id <> to_member_id", name="ck_settlement_distinct"),
        CheckConstraint("status IN ('pending','confirmed','rejected')", name="ck_settlement_status"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    from_member_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    to_member_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    amount_cents: Mapped[int] = mapped_column(Integer)
    date: Mapped[date] = mapped_column(Date)
    note: Mapped[str] = mapped_column(String(200), default="")
    # Only "confirmed" payments change balances (see services/balances.py).
    status: Mapped[str] = mapped_column(String(10), default="confirmed", server_default="confirmed")
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_settlements_created_by"), nullable=True
    )
    decided_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_settlements_decided_by"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    group: Mapped[Group] = relationship(back_populates="settlements")
    from_member: Mapped[Member] = relationship(foreign_keys=[from_member_id])
    to_member: Mapped[Member] = relationship(foreign_keys=[to_member_id])
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_user_id], lazy="selectin")
    decided_by: Mapped["User | None"] = relationship(foreign_keys=[decided_by_user_id], lazy="selectin")


class Activity(Base):
    """One change to a trip. `user_name` is a copy, so the history still reads well if names change."""

    __tablename__ = "activity"
    __table_args__ = ({"sqlite_autoincrement": True},)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_activity_user_id", ondelete="SET NULL"), nullable=True
    )
    user_name: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(30))
    summary: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    group: Mapped[Group] = relationship()
