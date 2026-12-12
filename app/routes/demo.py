"""Load the "Goa 2026" demo trip."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.routes.common import group_out
from app.schemas import GroupOut
from app.services.demo import load_demo

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def seed_demo(db: Session = Depends(get_db)):
    return group_out(load_demo(db))
