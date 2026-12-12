"""Expenses: add, list, read, edit (full replace) and delete."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Expense, ExpenseShare, Group
from app.routes.common import expense_out, get_group_or_404, member_names
from app.schemas import ExpenseIn, ExpenseOut
from app.services.money import to_cents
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
        raise HTTPException(
            status_code=422, detail=f"Payer (member id {body.payer_id}) is not a member of this group."
        )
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
        ExpenseShare(member_id=s.member_id, share_cents=s.share_cents, percent_bp=s.percent_bp)
        for s in shares
    ]


@router.get("", response_model=list[ExpenseOut])
def list_expenses(group_id: int, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    names = member_names(group)
    ordered = sorted(group.expenses, key=lambda e: (e.date, e.id), reverse=True)
    return [expense_out(e, names) for e in ordered]


@router.post("", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(group_id: int, body: ExpenseIn, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    expense = Expense(group_id=group.id)
    _apply(db, group, expense, body)
    db.add(expense)
    db.commit()
    db.refresh(expense)
    return expense_out(expense, member_names(group))


@router.get("/{expense_id}", response_model=ExpenseOut)
def get_expense(group_id: int, expense_id: int, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    return expense_out(_get_expense_or_404(db, group, expense_id), member_names(group))


@router.put("/{expense_id}", response_model=ExpenseOut)
def update_expense(group_id: int, expense_id: int, body: ExpenseIn, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    expense = _get_expense_or_404(db, group, expense_id)
    _apply(db, group, expense, body)
    db.commit()
    db.refresh(expense)
    return expense_out(expense, member_names(group))


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(group_id: int, expense_id: int, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    db.delete(_get_expense_or_404(db, group, expense_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
