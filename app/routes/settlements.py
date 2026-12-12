"""Settlement payments between members."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Settlement
from app.routes.common import get_group_or_404, member_names, settlement_out
from app.schemas import SettlementIn, SettlementOut
from app.services.money import to_cents

router = APIRouter(prefix="/api/groups/{group_id}/settlements", tags=["settlements"])


@router.get("", response_model=list[SettlementOut])
def list_settlements(group_id: int, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    names = member_names(group)
    ordered = sorted(group.settlements, key=lambda s: (s.date, s.id), reverse=True)
    return [settlement_out(s, names) for s in ordered]


@router.post("", response_model=SettlementOut, status_code=status.HTTP_201_CREATED)
def create_settlement(group_id: int, body: SettlementIn, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    names = member_names(group)
    for label, member_id in (("Payer", body.from_member_id), ("Receiver", body.to_member_id)):
        if member_id not in names:
            raise HTTPException(
                status_code=422, detail=f"{label} (member id {member_id}) is not a member of this group."
            )
    if body.from_member_id == body.to_member_id:
        raise HTTPException(status_code=422, detail="A member cannot pay themselves.")
    settlement = Settlement(
        group_id=group.id,
        from_member_id=body.from_member_id,
        to_member_id=body.to_member_id,
        amount_cents=to_cents(body.amount),
        date=body.date,
        note=body.note,
    )
    db.add(settlement)
    db.commit()
    db.refresh(settlement)
    return settlement_out(settlement, names)


@router.delete("/{settlement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_settlement(group_id: int, settlement_id: int, db: Session = Depends(get_db)):
    group = get_group_or_404(db, group_id)
    settlement = db.get(Settlement, settlement_id)
    if settlement is None or settlement.group_id != group.id:
        raise HTTPException(
            status_code=404, detail=f"Settlement {settlement_id} not found in this group."
        )
    db.delete(settlement)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
