"""Accounts and sessions: register, log in, log out, tokens, password hashing, session clean-up."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.security import SCRYPT_N, hash_password, verify_password
from tests.conftest import PASSWORD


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

    from app.core.security import _b64

    salt = b"0123456789abcdef"
    key = hashlib.scrypt(b"pw-123456", salt=salt, n=2**14, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)
    assert verify_password("pw-123456", f"scrypt${2**14}$8$1${_b64(salt)}${_b64(key)}")


# ---------- per-group access ----------


def _session_count(engine) -> int:
    with engine.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM sessions")).scalar()


def test_expired_sessions_are_deleted_at_next_login(client, anon):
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
