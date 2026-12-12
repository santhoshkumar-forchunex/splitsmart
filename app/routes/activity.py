"""Activity history of a trip: who changed what, newest first."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.auth import CurrentUser
from app.core.database import DbSession
from app.routes.common import require_access
from app.schemas import ActivityOut
from app.services.activity import recent


def as_utc(moment: datetime) -> datetime:
    """SQLite does not keep the time zone; stored times are UTC, so say so in the API
    (otherwise browsers read "10:51" as local time and show "5 h ago" in India)."""
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment


router = APIRouter(prefix="/api/groups/{group_id}/activity", tags=["activity"])


@router.get("", response_model=list[ActivityOut])
def list_activity(
    group_id: int,
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    require_access(db, group_id, user)
    return [
        ActivityOut(
            id=a.id,
            at=as_utc(a.created_at),
            user_name=a.user_name or "Someone",
            is_me=a.user_id == user.id,
            action=a.action,
            summary=a.summary,
        )
        for a in recent(db, group_id, limit)
    ]
