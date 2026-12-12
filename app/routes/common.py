"""Shared helpers for the routers: lookups that 404 and model-to-schema conversion."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Expense, Group, Settlement
from app.schemas import ExpenseOut, GroupOut, MemberOut, SettlementOut, ShareOut
from app.services.money import format_basis_points, format_cents


def get_group_or_404(db: Session, group_id: int) -> Group:
    group = db.get(Group, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail=f"Group {group_id} not found.")
    return group


def member_names(group: Group) -> dict[int, str]:
    return {m.id: m.name for m in group.members}


def group_out(group: Group) -> GroupOut:
    return GroupOut(
        id=group.id,
        name=group.name,
        currency=group.currency,
        is_demo=group.is_demo,
        members=[MemberOut(id=m.id, name=m.name) for m in group.members],
    )


def expense_out(expense: Expense, names: dict[int, str]) -> ExpenseOut:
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
    )


def settlement_out(s: Settlement, names: dict[int, str]) -> SettlementOut:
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
    )
