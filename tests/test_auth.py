"""Accounts, sessions and per-group access control."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.security import SCRYPT_N, hash_password, verify_password
from tests.conftest import PASSWORD, expense

# ---------- register / login / logout ----------


def test_register_sets_session_and_me(anon):
    r = anon.post("/api/auth/register", json={"email": "Ann@Example.com", "name": "Ann", "password": PASSWORD})
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == "ann@example.com" and body["token"]
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert anon.get("/api/auth/me").json()["name"] == "Ann"


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "name": "A", "password": PASSWORD},
        {"email": "a@b", "name": "A", "password": PASSWORD},
        {"email": "a@example.com", "name": "", "password": PASSWORD},
        {"email": "a@example.com", "name": "A", "password": "short"},
        {"email": "a@example.com", "name": "A", "password": "x" * 129},
        {"email": "a@example.com", "name": "A", "password": PASSWORD, "role": "admin"},
    ],
)
def test_register_invalid(anon, body):
    assert anon.post("/api/auth/register", json=body).status_code == 422


def test_register_duplicate_email_case_insensitive(client, anon):
    r = anon.post("/api/auth/register", json={"email": "TESTER@example.com", "name": "X", "password": PASSWORD})
    assert r.status_code == 409 and "already exists" in r.json()["detail"]


def test_login_logout(client, anon):
    r = anon.post("/api/auth/login", json={"email": "Tester@Example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["email"] == "tester@example.com"
    assert anon.get("/api/groups").status_code == 200
    assert anon.post("/api/auth/logout").status_code == 204
    assert anon.get("/api/groups").status_code == 401
    assert client.get("/api/groups").status_code == 200  # other sessions are unaffected


def test_login_failures_are_generic(client, anon):
    wrong = anon.post("/api/auth/login", json={"email": "tester@example.com", "password": "wrong password"})
    unknown = anon.post("/api/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Invalid email or password."}


def test_bearer_token(client, anon):
    token = anon.post("/api/auth/login", json={"email": "tester@example.com", "password": PASSWORD}).json()["token"]
    anon.cookies.clear()
    assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert anon.get("/api/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_expired_session_is_rejected(client):
    with client.engine.begin() as conn:
        conn.execute(
            text("UPDATE sessions SET expires_at = :t"),
            {"t": (datetime.now(UTC) - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S.%f")},
        )
    assert client.get("/api/auth/me").status_code == 401


def test_every_group_endpoint_needs_login(anon):
    for method, path in [
        ("GET", "/api/auth/me"),
        ("GET", "/api/groups"),
        ("POST", "/api/groups"),
        ("POST", "/api/groups/join"),
        ("GET", "/api/groups/1"),
        ("DELETE", "/api/groups/1"),
        ("POST", "/api/groups/1/invite"),
        ("POST", "/api/groups/1/members"),
        ("POST", "/api/groups/1/members/1/claim"),
        ("GET", "/api/groups/1/expenses"),
        ("GET", "/api/groups/1/balances"),
        ("GET", "/api/groups/1/settle-up"),
        ("GET", "/api/groups/1/summary"),
        ("GET", "/api/groups/1/settlements"),
        ("GET", "/api/groups/1/export/balances.csv"),
        ("POST", "/api/demo"),
    ]:
        r = anon.request(method, path, json={})
        assert r.status_code == 401, (method, path, r.status_code)
        assert r.json()["detail"] == "Please log in."


def test_password_hashing():
    stored = hash_password("s3cret-password")
    scheme, n, *_ = stored.split("$")
    assert scheme == "scrypt" and int(n) == SCRYPT_N
    assert verify_password("s3cret-password", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("x", "garbage")
    assert not verify_password("x", "md5$1$2$3$4$5")
    assert stored != hash_password("s3cret-password")  # random salt


def test_production_hash_parameters_verify():
    import hashlib

    from app.security import _b64

    salt = b"0123456789abcdef"
    key = hashlib.scrypt(b"pw-123456", salt=salt, n=2**14, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)
    assert verify_password("pw-123456", f"scrypt${2**14}$8$1${_b64(salt)}${_b64(key)}")


# ---------- per-group access ----------


def test_other_users_cannot_see_a_trip(client, other_client, trip):
    gid = trip["id"]
    assert other_client.get("/api/groups").json() == []
    for path in ("", "/expenses", "/balances", "/settle-up", "/summary", "/settlements", "/export/balances.csv"):
        r = other_client.get(f"/api/groups/{gid}{path}")
        assert r.status_code == 404 and r.json()["detail"] == f"Group {gid} not found.", path
    body = expense(trip["ids"]["Asha"], "10", [{"member_id": trip["ids"]["Ben"]}])
    assert other_client.post(f"/api/groups/{gid}/expenses", json=body).status_code == 404
    assert other_client.delete(f"/api/groups/{gid}").status_code == 404


def test_join_with_invite_code(client, other_client, trip):
    gid, code = trip["id"], trip["group"]["invite_code"]
    assert trip["group"]["role"] == "owner" and len(code) == 10
    joined = other_client.post("/api/groups/join", json={"code": f" {code[:5].lower()}-{code[5:]} "})
    assert joined.status_code == 200
    assert joined.json()["role"] == "member" and joined.json()["id"] == gid
    assert other_client.post("/api/groups/join", json={"code": code}).status_code == 200  # idempotent
    assert [g["role"] for g in other_client.get("/api/groups").json()] == ["member"]
    body = expense(trip["ids"]["Asha"], "10", [{"member_id": trip["ids"]["Ben"]}])
    assert other_client.post(f"/api/groups/{gid}/expenses", json=body).status_code == 201


def test_join_unknown_code(other_client):
    r = other_client.post("/api/groups/join", json={"code": "ZZZZZZZZZZ"})
    assert r.status_code == 404 and "Invite code not found" in r.json()["detail"]
    assert other_client.post("/api/groups/join", json={"code": "ab"}).status_code == 422


def test_owner_only_actions(client, other_client, trip):
    gid = trip["id"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    for method, path, action in [
        ("DELETE", f"/api/groups/{gid}", "delete the trip"),
        ("DELETE", f"/api/groups/{gid}/members/{trip['ids']['Dev']}", "remove members"),
        ("POST", f"/api/groups/{gid}/invite", "change the invite code"),
    ]:
        r = other_client.request(method, path)
        assert r.status_code == 403 and r.json()["detail"] == f"Only the trip owner can {action}.", path
    assert client.delete(f"/api/groups/{gid}/members/{trip['ids']['Dev']}").status_code == 204


def test_regenerate_invite_invalidates_old_code(client, other_client, trip):
    old = trip["group"]["invite_code"]
    new = client.post(f"/api/groups/{trip['id']}/invite").json()["invite_code"]
    assert new != old
    assert other_client.post("/api/groups/join", json={"code": old}).status_code == 404
    assert other_client.post("/api/groups/join", json={"code": new}).status_code == 200


def test_claim_and_unclaim_members(client, other_client, trip):
    gid, ids = trip["id"], trip["ids"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    r = other_client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    assert r.status_code == 200 and r.json()["is_me"]
    assert other_client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 200  # again: no-op
    g = other_client.get(f"/api/groups/{gid}").json()
    assert g["me_member_id"] == ids["Ben"]
    assert [m["name"] for m in g["members"] if m["linked"]] == ["Ben"]
    # Owner sees Ben as linked, but not as "me".
    owner_view = client.get(f"/api/groups/{gid}").json()
    assert owner_view["me_member_id"] is None and any(m["linked"] and not m["is_me"] for m in owner_view["members"])
    # One member per user; one user per member.
    assert other_client.post(f"/api/groups/{gid}/members/{ids['Chen']}/claim").status_code == 409
    assert client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 409
    # Only the linked user or the owner may unlink.
    client.post(f"/api/groups/{gid}/members/{ids['Asha']}/claim")
    assert other_client.delete(f"/api/groups/{gid}/members/{ids['Asha']}/claim").status_code == 403
    assert other_client.delete(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 204
    assert other_client.delete(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 409
    assert client.delete(f"/api/groups/{gid}/members/{ids['Asha']}/claim").status_code == 204
    assert client.post(f"/api/groups/{gid}/members/999/claim").status_code == 404


def test_add_member_as_me(client, trip):
    r = client.post(f"/api/groups/{trip['id']}/members", json={"name": "Tess", "is_me": True})
    assert r.status_code == 201 and r.json()["is_me"]
    assert client.get(f"/api/groups/{trip['id']}").json()["me_member_id"] == r.json()["id"]
    again = client.post(f"/api/groups/{trip['id']}/members", json={"name": "Tess2", "is_me": True})
    assert again.status_code == 409


def test_create_group_with_my_name(client):
    g = client.post("/api/groups", json={"name": "T", "members": ["Ann", "Bob"], "my_name": "Zoe"}).json()
    assert [m["name"] for m in g["members"]] == ["Zoe", "Ann", "Bob"]
    assert g["me_member_id"] == g["members"][0]["id"]
    g2 = client.post("/api/groups", json={"name": "T2", "members": ["Ann", "Bob"], "my_name": "bob"}).json()
    assert [m["name"] for m in g2["members"]] == ["Ann", "Bob"]
    assert g2["me_member_id"] == g2["members"][1]["id"]


def test_expense_edit_permissions(client, other_client, trip):
    gid, ids = trip["id"], trip["ids"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    owners = client.post(
        f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "10", [{"member_id": ids["Ben"]}])
    ).json()
    mine = other_client.post(
        f"/api/groups/{gid}/expenses", json=expense(ids["Ben"], "20", [{"member_id": ids["Asha"]}])
    ).json()
    flags = {x["id"]: x["can_edit"] for x in other_client.get(f"/api/groups/{gid}/expenses").json()}
    assert flags == {owners["id"]: False, mine["id"]: True}
    edit = expense(ids["Ben"], "25", [{"member_id": ids["Asha"]}])
    assert other_client.put(f"/api/groups/{gid}/expenses/{mine['id']}", json=edit).status_code == 200
    r = other_client.put(f"/api/groups/{gid}/expenses/{owners['id']}", json=edit)
    assert r.status_code == 403 and "Only the person who added this expense" in r.json()["detail"]
    assert other_client.delete(f"/api/groups/{gid}/expenses/{owners['id']}").status_code == 403
    assert client.delete(f"/api/groups/{gid}/expenses/{mine['id']}").status_code == 204  # owner may


def test_first_account_adopts_level1_trips(engine, make_client):
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO groups (name, currency, is_demo, created_at, invite_code) "
                "VALUES ('Old trip', 'INR', 0, '2026-01-01', 'OLDTRIP234')"
            )
        )
    first = make_client("first@example.com")
    second = make_client("second@example.com")
    assert [(g["name"], g["role"]) for g in first.get("/api/groups").json()] == [("Old trip", "owner")]
    assert second.get("/api/groups").json() == []


def test_demo_is_per_user(client, other_client):
    mine = client.post("/api/demo").json()
    theirs = other_client.post("/api/demo").json()
    assert mine["role"] == "owner"
    assert next(m for m in mine["members"] if m["id"] == mine["me_member_id"])["name"] == "Diya"
    again = client.post("/api/demo").json()
    assert client.get(f"/api/groups/{mine['id']}").status_code == 404
    assert other_client.get(f"/api/groups/{theirs['id']}").status_code == 200  # untouched
    assert [g["id"] for g in client.get("/api/groups").json()] == [again["id"]]
