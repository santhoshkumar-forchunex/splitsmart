"""Activity history of a trip: who changed what, newest first."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.auth import CurrentUser
from app.database import DbSession
from app.routes.common import group_access
from app.schemas import ActivityOut
from app.services.activity import recent

router = APIRouter(prefix="/api/groups/{group_id}/activity", tags=["activity"])


@router.get("", response_model=list[ActivityOut])
def list_activity(
    group_id: int,
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    group_access(db, group_id, user)
    return [
        ActivityOut(
            id=a.id,
            at=a.created_at,
            user_name=a.user_name or "Someone",
            is_me=a.user_id == user.id,
            action=a.action,
            summary=a.summary,
        )
        for a in recent(db, group_id, limit)
    ]
