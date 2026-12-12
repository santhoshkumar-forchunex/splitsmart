"""Regression tests for the Level 2 self-review findings (docs/level2-review.md)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import insert, text, update
from sqlalchemy.orm import object_session

from app.models import GroupAccess, Member
from app.routes import groups as groups_routes
from tests.conftest import PASSWORD


def _session_count(engine) -> int:
    with engine.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM sessions")).scalar()


def test_expired_sessions_are_deleted_at_next_login(client, anon):
    """Iteration 1, finding 1."""
    past = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S.%f")
    with client.engine.begin() as conn:
        conn.execute(text("UPDATE sessions SET expires_at = :t"), {"t": past})
    assert _session_count(client.engine) == 1
    r = anon.post("/api/auth/login", json={"email": "tester@example.com", "password": PASSWORD})
    assert r.status_code == 200
    assert _session_count(client.engine) == 1  # the expired one is gone, the new one is there
    assert anon.get("/api/auth/me").status_code == 200


def test_live_sessions_are_kept_at_login(client, anon):
    anon.post("/api/auth/login", json={"email": "tester@example.com", "password": PASSWORD})
    assert _session_count(client.engine) == 2
    assert client.get("/api/auth/me").status_code == 200


def test_claim_race_same_member(client, other_client, trip, monkeypatch):
    """Iteration 1, finding 3: someone else links the member between our check and our write."""
    gid, ids = trip["id"], trip["ids"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    other_id = other_client.user["id"]

    def concurrent_claim(access):
        db = object_session(access.group)
        db.execute(update(Member).where(Member.id == ids["Ben"]).values(user_id=other_id))

    monkeypatch.setattr(groups_routes, "_ensure_not_linked_elsewhere", concurrent_claim)
    r = client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    assert r.status_code == 409 and r.json()["detail"] == "Ben was just linked to another account."
    members = {m["name"]: m for m in client.get(f"/api/groups/{gid}").json()["members"]}
    assert members["Ben"]["linked"] is False  # rolled back, nobody linked by the race


def test_claim_race_two_members_same_user(client, trip, monkeypatch):
    """Iteration 1, finding 3: one user claims two members at once -> 409, not 500."""
    gid, ids = trip["id"], trip["ids"]
    assert client.post(f"/api/groups/{gid}/members/{ids['Asha']}/claim").status_code == 200
    monkeypatch.setattr(groups_routes, "_ensure_not_linked_elsewhere", lambda access: None)
    r = client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    assert r.status_code == 409 and "already linked to another member" in r.json()["detail"]
    assert client.get(f"/api/groups/{gid}").json()["me_member_id"] == ids["Asha"]


def test_join_race_same_user(client, other_client, trip, monkeypatch):
    """Iteration 1, finding 4: a second join request committed first -> 200, not 500."""
    original = groups_routes.grant

    def grant_after_concurrent_join(group, user, role):
        db = object_session(group)
        db.execute(
            insert(GroupAccess).values(group_id=group.id, user_id=user.id, role=role, joined_at=datetime.now(UTC))
        )
        db.commit()  # the other request wins
        return original(group, user, role)

    monkeypatch.setattr(groups_routes, "grant", grant_after_concurrent_join)
    r = other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    assert r.status_code == 200 and r.json()["role"] == "member"
