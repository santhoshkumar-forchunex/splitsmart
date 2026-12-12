"""Who is calling: the current user from the session cookie or a Bearer token."""

import os
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select

from app.database import DbSession
from app.models import AuthSession, User
from app.security import hash_token, new_session_token

SESSION_COOKIE = "splitsmart_session"
SESSION_DAYS = 30
SECURE_COOKIES = os.environ.get("SPLITSMART_SECURE_COOKIES") == "1"


def _token_from_request(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(SESSION_COOKIE)


def _aware(moment: datetime) -> datetime:
    # SQLite returns naive datetimes; they are stored in UTC.
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def current_user(request: Request, db: DbSession) -> User:
    token = _token_from_request(request)
    if token:
        session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        if session is not None and _aware(session.expires_at) > datetime.now(UTC):
            return session.user
    raise HTTPException(status_code=401, detail="Please log in.")


CurrentUser = Annotated[User, Depends(current_user)]


def start_session(db: DbSession, user: User, response: Response) -> str:
    """Create a session, set the cookie and return the token (for API clients)."""
    token = new_session_token()
    now = datetime.now(UTC)
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))  # housekeeping: drop dead sessions
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=now + timedelta(days=SESSION_DAYS),
        )
    )
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="strict",
        secure=SECURE_COOKIES,
        path="/",
    )
    return token


def end_session(request: Request, db: DbSession, response: Response) -> None:
    token = _token_from_request(request)
    if token:
        session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        if session is not None:
            db.delete(session)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
