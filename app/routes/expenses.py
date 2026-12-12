"""Expenses: add, list, read, edit (full replace) and delete."""

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.database import DbSession
from app.models import Expense, ExpenseShare, Group
from app.routes.common import Access, can_edit_expense, expense_out, group_access, member_names
from app.schemas import ExpenseIn, ExpenseOut
from app.services.activity import record
from app.services.money import format_cents, to_cents
from app.services.splits import SplitError, SplitRequest, compute_shares

router = APIRouter(prefix="/api/groups/{group_id}/expenses", tags=["expenses"])


def _get_expense_or_404(db: Session, group: Group, expense_id: int) -> Expense:
    expense = db.get(Expense, expense_id)
    if expense is None or expense.group_id != group.id:
        raise HTTPException(status_code=404, detail=f"Expense {expense_id} not found in this group.")
    return expense


def _apply(db: Session, group: Group, expense: Expense, body: ExpenseIn) -> None:
    """Validate `body` against the group and write it into `expense` (new or existing)."""
    names = member_names(group)
    if body.payer_id not in names:
        raise HTTPException(status_code=422, detail=f"Payer (member id {body.payer_id}) is not a member of this group.")
    amount_cents = to_cents(body.amount)
    requests = [SplitRequest(s.member_id, s.amount, s.percent) for s in body.splits]
    try:
        shares = compute_shares(amount_cents, body.split_type, requests, names)
    except SplitError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    expense.description = body.description
    expense.amount_cents = amount_cents
    expense.payer_id = body.payer_id
    expense.date = body.date
    expense.category = body.category
    expense.split_type = body.split_type
    if expense.shares:
        # Delete old shares before inserting new ones (unique expense_id + member_id).
        expense.shares.clear()
        db.flush()
    expense.shares = [
        ExpenseShare(member_id=s.member_id, share_cents=s.share_cents, percent_bp=s.percent_bp) for s in shares
    ]


def _describe(group: Group, expense: Expense) -> str:
    payer = member_names(group)[expense.payer_id]
    return f"'{expense.description}' {format_cents(expense.amount_cents)} {group.currency}, paid by {payer}"


def _require_edit(access: Access, expense: Expense, action: str) -> None:
    if not can_edit_expense(access, expense):
        raise HTTPException(
            status_code=403, detail=f"Only the person who added this expense or the trip owner can {action} it."
        )


@router.get("", response_model=list[ExpenseOut])
def list_expenses(group_id: int, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    names = member_names(access.group)
    ordered = sorted(access.group.expenses, key=lambda e: (e.date, e.id), reverse=True)
    return [expense_out(e, names, access) for e in ordered]


@router.post("", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(group_id: int, body: ExpenseIn, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    expense = Expense(group_id=access.group.id, created_by_user_id=user.id)
    _apply(db, access.group, expense, body)
    db.add(expense)
    record(db, access.group, user, "expense_added", f"added {_describe(access.group, expense)}")
    db.commit()
    db.refresh(expense)
    return expense_out(expense, member_names(access.group), access)


@router.get("/{expense_id}", response_model=ExpenseOut)
def get_expense(group_id: int, expense_id: int, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    return expense_out(_get_expense_or_404(db, access.group, expense_id), member_names(access.group), access)


@router.put("/{expense_id}", response_model=ExpenseOut)
def update_expense(group_id: int, expense_id: int, body: ExpenseIn, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    expense = _get_expense_or_404(db, access.group, expense_id)
    _require_edit(access, expense, "edit")
    before = _describe(access.group, expense)
    _apply(db, access.group, expense, body)
    after = _describe(access.group, expense)
    record(
        db, access.group, user, "expense_edited", f"edited {before}" + (f" → now {after}" if after != before else "")
    )
    db.commit()
    db.refresh(expense)
    return expense_out(expense, member_names(access.group), access)


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(group_id: int, expense_id: int, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    expense = _get_expense_or_404(db, access.group, expense_id)
    _require_edit(access, expense, "delete")
    record(db, access.group, user, "expense_deleted", f"deleted {_describe(access.group, expense)}")
    db.delete(expense)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
