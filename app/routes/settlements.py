"""Settlement payments between members, with confirmation by the person who received the money."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response, status

from app.core.auth import CurrentUser
from app.core.database import DbSession
from app.models import Settlement, User
from app.routes.common import (
    Access,
    can_confirm_payment,
    can_delete_payment,
    group_access,
    member_names,
    settlement_out,
)
from app.schemas import SettlementIn, SettlementOut
from app.services.activity import record
from app.services.money import format_cents, to_cents

router = APIRouter(prefix="/api/groups/{group_id}/settlements", tags=["settlements"])


def _describe(access: Access, s: Settlement) -> str:
    names = member_names(access.group)
    amount = f"{format_cents(s.amount_cents)} {access.group.currency}"
    return f"{names[s.from_member_id]} → {names[s.to_member_id]} {amount}"


def _find(access: Access, settlement_id: int) -> Settlement:
    settlement = next((s for s in access.group.settlements if s.id == settlement_id), None)
    if settlement is None:
        raise HTTPException(status_code=404, detail=f"Settlement {settlement_id} not found in this group.")
    return settlement


@router.get("", response_model=list[SettlementOut])
def list_settlements(group_id: int, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    names = member_names(access.group)
    ordered = sorted(access.group.settlements, key=lambda s: (s.date, s.id), reverse=True)
    return [settlement_out(s, names, access) for s in ordered]


@router.post("", response_model=SettlementOut, status_code=status.HTTP_201_CREATED)
def create_settlement(group_id: int, body: SettlementIn, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    group = access.group
    names = member_names(group)
    for label, member_id in (("Payer", body.from_member_id), ("Receiver", body.to_member_id)):
        if member_id not in names:
            raise HTTPException(
                status_code=422, detail=f"{label} (member id {member_id}) is not a member of this group."
            )
    if body.from_member_id == body.to_member_id:
        raise HTTPException(status_code=422, detail="A member cannot pay themselves.")
    settlement = Settlement(
        from_member_id=body.from_member_id,
        to_member_id=body.to_member_id,
        amount_cents=to_cents(body.amount),
        date=body.date,
        note=body.note,
        status="pending",
        created_by_user_id=user.id,
    )
    # The receiver (or the owner, for a receiver without an account) needs no second step.
    if can_confirm_payment(access, settlement):
        settlement.status = "confirmed"
        settlement.decided_by_user_id = user.id
        settlement.decided_at = datetime.now(UTC)
    group.settlements.append(settlement)
    state = "confirmed" if settlement.status == "confirmed" else "awaiting confirmation"
    record(db, group, user, "payment_recorded", f"recorded payment {_describe(access, settlement)} ({state})")
    db.commit()
    db.refresh(settlement)
    return settlement_out(settlement, names, access)


def _decide(group_id: int, settlement_id: int, user: User, db, new_status: str) -> SettlementOut:
    access = group_access(db, group_id, user)
    settlement = _find(access, settlement_id)
    if settlement.status != "pending":
        raise HTTPException(status_code=409, detail=f"This payment is already {settlement.status}.")
    if not can_confirm_payment(access, settlement):
        receiver = member_names(access.group)[settlement.to_member_id]
        raise HTTPException(
            status_code=403,
            detail=f"Only {receiver}, who received the money, can confirm or reject this payment.",
        )
    settlement.status = new_status
    settlement.decided_by_user_id = user.id
    settlement.decided_at = datetime.now(UTC)
    verb = "confirmed" if new_status == "confirmed" else "rejected (money not received)"
    record(db, access.group, user, f"payment_{new_status}", f"{verb} payment {_describe(access, settlement)}")
    db.commit()
    db.refresh(settlement)
    return settlement_out(settlement, member_names(access.group), access)


@router.post("/{settlement_id}/confirm", response_model=SettlementOut)
def confirm_settlement(group_id: int, settlement_id: int, user: CurrentUser, db: DbSession):
    return _decide(group_id, settlement_id, user, db, "confirmed")


@router.post("/{settlement_id}/reject", response_model=SettlementOut)
def reject_settlement(group_id: int, settlement_id: int, user: CurrentUser, db: DbSession):
    return _decide(group_id, settlement_id, user, db, "rejected")


@router.delete("/{settlement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_settlement(group_id: int, settlement_id: int, user: CurrentUser, db: DbSession):
    access = group_access(db, group_id, user)
    settlement = _find(access, settlement_id)
    if not can_delete_payment(access, settlement):
        raise HTTPException(
            status_code=403,
            detail="Only the trip owner can delete a confirmed payment. The person who recorded a payment "
            "can delete it while it is pending or rejected.",
        )
    record(
        db,
        access.group,
        user,
        "payment_deleted",
        f"deleted {settlement.status} payment {_describe(access, settlement)}",
    )
    access.group.settlements.remove(settlement)
    db.delete(settlement)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
