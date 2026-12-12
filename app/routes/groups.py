"""Groups and members."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Expense, ExpenseShare, Group, Member, Settlement
from app.routes.common import get_group_or_404, group_out
from app.schemas import GroupCreate, GroupListItem, GroupOut, MemberCreate, MemberOut

router = APIRouter(prefix="/api/groups", tags=["groups"])


def _check_unique_names(existing: list[str], new: list[str]) -> None:
    seen = {n.casefold() for n in existing}
    for name in new:
        key = name.casefold()
        if key in seen:
            raise HTTPException(
                status_code=409, detail=f"A member named '{name}' is already in this group."
            )
        seen.add(key)


def _commit_members(db: Session, name: str) -> None:
    """Commit, turning a unique-name race (two requests adding the same name) into a 409."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail=f"A member named '{name}' is already in this group."
        ) from None


@router.get("", response_model=list[GroupListItem])
def list_groups(db: Session = Depends(get_db)):
    member_count = (
        select(func.count(Member.id)).where(Member.group_id == Group.id).scalar_subquery()
    )
    expense_count = (
        select(func.count(Expense.id)).where(Expense.group_id == Group.id).scalar_subquery()
    )
    rows = db.execute(
        select(Group, member_count, expense_count).order_by(Group.created_at.desc(), Group.id.desc())
    ).all()
    return [
        GroupListItem(
            id=g.id,
            name=g.name,
            currency=g.currency,
            is_demo=g.is_demo,
            member_count=mc,
            expense_count=ec,
        )
        for g, mc, ec in rows
    ]


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def create_group(body: GroupCreate, db: Session = Depends(get_db)):
    _check_unique_names([], body.members)
    group = Group(name=body.name, currency=body.currency)
    group.members = [Member(name=n) for n in body.members]
    db.add(group)
    db.commit()
    db.refresh(group)
    return group_out(group)


@router.get("/{group_id}", response_model=GroupOut)
def get_group(group_id: int, db: Session = Depends(get_db)):
    return group_out(get_group_or_404(db, group_id))


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(group_id: int, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    db.delete(group)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{group_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(group_id: int, body: MemberCreate, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    _check_unique_names([m.name for m in group.members], [body.name])
    member = Member(group_id=group.id, name=body.name)
    db.add(member)
    _commit_members(db, body.name)
    db.refresh(member)
    return MemberOut(id=member.id, name=member.name)


@router.delete("/{group_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(group_id: int, member_id: int, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    member = db.get(Member, member_id)
    if member is None or member.group_id != group.id:
        raise HTTPException(status_code=404, detail=f"Member {member_id} not found in this group.")

    expense_refs = db.scalar(
        select(func.count(func.distinct(Expense.id)))
        .select_from(Expense)
        .outerjoin(ExpenseShare, ExpenseShare.expense_id == Expense.id)
        .where(or_(Expense.payer_id == member_id, ExpenseShare.member_id == member_id))
    )
    settlement_refs = db.scalar(
        select(func.count(Settlement.id)).where(
            or_(Settlement.from_member_id == member_id, Settlement.to_member_id == member_id)
        )
    )
    if expense_refs or settlement_refs:
        raise HTTPException(
            status_code=409,
            detail=(
                f"{member.name} cannot be removed: they appear in {expense_refs} expense(s) "
                f"and {settlement_refs} settlement(s). Edit or delete those first."
            ),
        )
    db.delete(member)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
