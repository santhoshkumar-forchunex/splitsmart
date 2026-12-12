"""Load the "Goa 2026" demo trip."""

from fastapi import APIRouter, status

from app.core.auth import CurrentUser
from app.core.database import DbSession
from app.routes.common import group_access, group_out
from app.schemas import GroupOut
from app.services.demo import load_demo

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def seed_demo(user: CurrentUser, db: DbSession):
    group = load_demo(db, user)
    return group_out(group_access(db, group.id, user))
