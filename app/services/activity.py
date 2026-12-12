"""Activity history: record who changed what in a trip."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Activity, Group, User

MAX_SUMMARY = 300


def record(db: Session, group: Group, user: User | None, action: str, summary: str) -> None:
    """Add an activity row to the current transaction (committed with the change itself)."""
    if len(summary) > MAX_SUMMARY:
        summary = summary[: MAX_SUMMARY - 1] + "…"
    db.add(
        Activity(
            group=group,
            user_id=user.id if user else None,
            user_name=user.name if user else "",
            action=action,
            summary=summary,
        )
    )


def recent(db: Session, group_id: int, limit: int) -> list[Activity]:
    query = select(Activity).where(Activity.group_id == group_id).order_by(Activity.id.desc()).limit(limit)
    return list(db.scalars(query))
