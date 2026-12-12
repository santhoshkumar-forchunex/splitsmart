"""Groups (trips), members, invites and "This is me" links. Every endpoint needs a login."""

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.database import DbSession
from app.models import Expense, ExpenseShare, Group, GroupAccess, Member, Settlement, new_invite_code
from app.routes.common import Access, grant, group_access, group_out
from app.schemas import GroupCreate, GroupListItem, GroupOut, InviteOut, JoinIn, MemberCreate, MemberOut
from app.services.activity import record

router = APIRouter(prefix="/api/groups", tags=["groups"])


def _check_unique_names(existing: list[str], new: list[str]) -> None:
    seen = {n.casefold() for n in existing}
    for name in new:
        key = name.casefold()
        if key in seen:
            raise HTTPException(status_code=409, detail=f"A member named '{name}' is already in this group.")
        seen.add(key)


def _commit_members(db: Session, name: str) -> None:
    """Commit, turning a unique-name race (two requests adding the same name) into a 409."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"A member named '{name}' is already in this group.") from None


def _get_member(access: Access, member_id: int) -> Member:
    member = next((m for m in access.group.members if m.id == member_id), None)
    if member is None:
        raise HTTPException(status_code=404, detail=f"Member {member_id} not found in this group.")
    return member


def _ensure_not_linked_elsewhere(access: Access) -> None:
    current = access.me_member_id
    if current is not None:
        name = next(m.name for m in access.group.members if m.id == current)
        raise HTTPException(
            status_code=409, detail=f"You are already {name} in this trip. Use 'Not me' on {name} first."
        )


@router.get("", response_model=list[GroupListItem])
def list_groups(user: CurrentUser, db: DbSession):
    member_count = select(func.count(Member.id)).where(Member.group_id == Group.id).scalar_subquery()
    expense_count = select(func.count(Expense.id)).where(Expense.group_id == Group.id).scalar_subquery()
    rows = db.execute(
        select(Group, GroupAccess.role, member_count, expense_count)
        .join(GroupAccess, (GroupAccess.group_id == Group.id) & (GroupAccess.user_id == user.id))
        .order_by(Group.created_at.desc(), Group.id.desc())
    ).all()
    return [
        GroupListItem(
            id=g.id,
            name=g.name,
            currency=g.currency,
            is_demo=g.is_demo,
            member_count=mc,
            expense_count=ec,
            role=role,
        )
        for g, role, mc, ec in rows
    ]


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def create_group(body: GroupCreate, user: CurrentUser, db: DbSession):
    names = list(body.members)
    if body.my_name and body.my_name.casefold() not in {n.casefold() for n in names}:
        names.insert(0, body.my_name)
    _check_unique_names([], names)
    group = Group(name=body.name, currency=body.currency)
    group.members = [
        Member(name=n, user_id=user.id if body.my_name and n.casefold() == body.my_name.casefold() else None)
        for n in names
    ]
    db.add(group)
    grant(group, user, "owner")
    record(db, group, user, "trip_created", f"created the trip with {len(names)} members: {', '.join(names)}")
    db.commit()
    db.refresh(group)
    return group_out(group_access(db, group.id, user))


@router.post("/join", response_model=GroupOut)
def join_group(body: JoinIn, user: CurrentUser, db: DbSession):
    group = db.scalar(select(Group).where(Group.invite_code == body.code))
    if group is None:
        raise HTTPException(status_code=404, detail="Invite code not found. Check it with the trip owner.")
    if not any(a.user_id == user.id for a in group.access):
        grant(group, user, "member")
        record(db, group, user, "joined", "joined the trip with the invite code")
        try:
            db.commit()
        except IntegrityError:  # the same user joined at the same moment (double click, two tabs)
            db.rollback()
            db.refresh(group)
    return group_out(group_access(db, group.id, user))


@router.get("/{group_id}", response_model=GroupOut)
def get_group(group_id: int, user: CurrentUser, db: DbSession):
    return group_out(group_access(db, group_id, user))


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(group_id: int, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    access.require_owner("delete the trip")
    db.delete(access.group)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{group_id}/invite", response_model=InviteOut)
def regenerate_invite(group_id: int, user: CurrentUser, db: DbSession):
    """Make a new invite code; the old one stops working."""
    access = group_access(db, group_id, user)
    access.require_owner("change the invite code")
    access.group.invite_code = new_invite_code()
    record(db, access.group, user, "invite_changed", "made a new invite code (the old one stopped working)")
    db.commit()
    return InviteOut(invite_code=access.group.invite_code)


@router.post("/{group_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(group_id: int, body: MemberCreate, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    group = access.group
    if body.is_me:
        _ensure_not_linked_elsewhere(access)
    _check_unique_names([m.name for m in group.members], [body.name])
    member = Member(group_id=group.id, name=body.name, user_id=user.id if body.is_me else None)
    db.add(member)
    record(db, group, user, "member_added", f"added {body.name}" + (" (themselves)" if body.is_me else ""))
    _commit_members(db, body.name)
    db.refresh(member)
    return MemberOut(id=member.id, name=member.name, linked=body.is_me, is_me=body.is_me)


@router.post("/{group_id}/members/{member_id}/claim", response_model=MemberOut)
def claim_member(group_id: int, member_id: int, user: CurrentUser, db: DbSession):
    """'This is me': link a member to the caller's account."""
    access = group_access(db, group_id, user)
    member = _get_member(access, member_id)
    if member.user_id == user.id:
        return MemberOut(id=member.id, name=member.name, linked=True, is_me=True)
    if member.user_id is not None:
        raise HTTPException(status_code=409, detail=f"{member.name} is already linked to another account.")
    _ensure_not_linked_elsewhere(access)
    # Conditional update: if someone else claimed this member a moment ago, nothing changes.
    # The unique (group, user) constraint stops one user claiming two members at the same moment.
    try:
        claimed = db.execute(
            update(Member).where(Member.id == member.id, Member.user_id.is_(None)).values(user_id=user.id)
        ).rowcount
        if claimed == 1:
            record(db, access.group, user, "member_claimed", f"said 'This is me' on {member.name}")
            db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="You are already linked to another member of this trip.") from None
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"{member.name} was just linked to another account.")
    db.refresh(member)
    return MemberOut(id=member.id, name=member.name, linked=True, is_me=True)


@router.delete("/{group_id}/members/{member_id}/claim", status_code=status.HTTP_204_NO_CONTENT)
def unclaim_member(group_id: int, member_id: int, user: CurrentUser, db: DbSession):
    """'Not me': remove the link. Allowed for the linked user and for the owner."""
    access = group_access(db, group_id, user)
    member = _get_member(access, member_id)
    if member.user_id is None:
        raise HTTPException(status_code=409, detail=f"{member.name} is not linked to an account.")
    if member.user_id != user.id:
        access.require_owner("unlink another person")
    who = "themselves" if member.user_id == user.id else "the account"
    member.user_id = None
    record(db, access.group, user, "member_unclaimed", f"unlinked {who} from {member.name}")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{group_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(group_id: int, member_id: int, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    access.require_owner("remove members")
    member = _get_member(access, member_id)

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
    record(db, access.group, user, "member_removed", f"removed {member.name}")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
