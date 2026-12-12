"""Accounts: register, log in, log out, who am I."""

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.auth import CurrentUser, end_session, start_session
from app.core.database import DbSession
from app.core.ratelimit import AuthRateLimit
from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.models import Group, GroupAccess, User
from app.routes.common import grant
from app.schemas import AuthOut, LoginIn, RegisterIn, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_out(user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, name=user.name)


def _adopt_legacy_groups(db: DbSession, user: User) -> None:
    """Trips created before accounts existed have no owner. The first account registered becomes their owner."""
    if db.scalar(select(func.count(User.id))) != 1:
        return
    owned = select(GroupAccess.group_id)
    for group in db.scalars(select(Group).where(Group.id.not_in(owned))).all():
        grant(group, user, "owner")


@router.post("/register", response_model=AuthOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, response: Response, db: DbSession, _limit: AuthRateLimit):
    if db.scalar(select(User).where(User.email == body.email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please log in.")
    user = User(email=body.email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # two registrations with the same email at the same moment
        db.rollback()
        raise HTTPException(
            status_code=409, detail="An account with this email already exists. Please log in."
        ) from None
    _adopt_legacy_groups(db, user)
    db.commit()
    token = start_session(db, user, response)
    return AuthOut(user=_user_out(user), token=token)


@router.post("/login", response_model=AuthOut)
def login(body: LoginIn, response: Response, db: DbSession, _limit: AuthRateLimit):
    user = db.scalar(select(User).where(User.email == body.email))
    # Always run one hash check, so unknown emails take as long as wrong passwords.
    valid = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not valid:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = start_session(db, user, response)
    return AuthOut(user=_user_out(user), token=token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DbSession):
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    end_session(request, db, response)
    return response


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return _user_out(user)
