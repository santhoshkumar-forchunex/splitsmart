"""Shared helpers for the routers: access checks that 404/403 and model-to-schema conversion."""

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Expense, Group, GroupAccess, Settlement, User
from app.schemas import ExpenseOut, GroupOut, MemberOut, SettlementOut, ShareOut
from app.services.money import format_basis_points, format_cents


@dataclass(frozen=True)
class Access:
    """A group opened by a user, with that user's role and member (if linked)."""

    group: Group
    user: User
    role: str

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"

    @property
    def me_member_id(self) -> int | None:
        return next((m.id for m in self.group.members if m.user_id == self.user.id), None)

    def require_owner(self, action: str) -> None:
        if not self.is_owner:
            raise HTTPException(status_code=403, detail=f"Only the trip owner can {action}.")


def group_access(db: Session, group_id: int, user: User) -> Access:
    """Open a group for `user`. Unknown and inaccessible groups both answer 404, so the
    response does not reveal whether a trip exists."""
    group = db.get(Group, group_id)
    row = None if group is None else next((a for a in group.access if a.user_id == user.id), None)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Group {group_id} not found.")
    return Access(group=group, user=user, role=row.role)


def require_access(db: Session, group_id: int, user: User) -> str:
    """Like `group_access`, but only checks the access row and returns the role: one query,
    without loading the trip's members, expenses and payments."""
    role = db.scalar(select(GroupAccess.role).where(GroupAccess.group_id == group_id, GroupAccess.user_id == user.id))
    if role is None:
        raise HTTPException(status_code=404, detail=f"Group {group_id} not found.")
    return role


def grant(group: Group, user: User, role: str) -> GroupAccess:
    row = GroupAccess(user_id=user.id, role=role)
    group.access.append(row)
    return row


def member_names(group: Group) -> dict[int, str]:
    return {m.id: m.name for m in group.members}


def group_out(access: Access) -> GroupOut:
    group, user = access.group, access.user
    return GroupOut(
        id=group.id,
        name=group.name,
        currency=group.currency,
        is_demo=group.is_demo,
        members=[
            MemberOut(id=m.id, name=m.name, linked=m.user_id is not None, is_me=m.user_id == user.id)
            for m in group.members
        ],
        role=access.role,
        invite_code=group.invite_code,
        me_member_id=access.me_member_id,
    )


def can_edit_expense(access: Access, expense: Expense) -> bool:
    return access.is_owner or expense.created_by_user_id == access.user.id


def expense_out(expense: Expense, names: dict[int, str], access: Access | None = None) -> ExpenseOut:
    return ExpenseOut(
        id=expense.id,
        group_id=expense.group_id,
        description=expense.description,
        amount_cents=expense.amount_cents,
        amount=format_cents(expense.amount_cents),
        payer_id=expense.payer_id,
        payer_name=names[expense.payer_id],
        date=expense.date,
        category=expense.category,
        split_type=expense.split_type,
        splits=[
            ShareOut(
                member_id=s.member_id,
                member_name=names[s.member_id],
                share_cents=s.share_cents,
                share=format_cents(s.share_cents),
                percent=None if s.percent_bp is None else format_basis_points(s.percent_bp),
            )
            for s in expense.shares
        ],
        can_edit=True if access is None else can_edit_expense(access, expense),
    )


def can_confirm_payment(access: Access, s: Settlement) -> bool:
    """The receiver confirms a payment. A receiver without an account is represented by the
    trip owner, who keeps the books for friends who are offline."""
    receiver = next((m for m in access.group.members if m.id == s.to_member_id), None)
    if receiver is not None and receiver.user_id is not None:
        return receiver.user_id == access.user.id
    return access.is_owner


def can_delete_payment(access: Access, s: Settlement) -> bool:
    return access.is_owner or (s.status != "confirmed" and s.created_by_user_id == access.user.id)


def settlement_out(s: Settlement, names: dict[int, str], access: Access) -> SettlementOut:
    people = {u.id: u.name for u in (s.created_by, s.decided_by) if u is not None}
    return SettlementOut(
        id=s.id,
        group_id=s.group_id,
        from_member_id=s.from_member_id,
        from_name=names[s.from_member_id],
        to_member_id=s.to_member_id,
        to_name=names[s.to_member_id],
        amount_cents=s.amount_cents,
        amount=format_cents(s.amount_cents),
        date=s.date,
        note=s.note,
        status=s.status,
        recorded_by=people.get(s.created_by_user_id),
        decided_by=people.get(s.decided_by_user_id),
        can_confirm=s.status == "pending" and can_confirm_payment(access, s),
        can_delete=can_delete_payment(access, s),
    )
