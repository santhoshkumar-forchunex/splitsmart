"""Auth hardening (Level 2 upgrade 5): rate limits and security headers."""

import pytest

from app.ratelimit import RateLimiter, _parse, auth_limiter
from tests.conftest import PASSWORD


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_limiter_sliding_window():
    clock = FakeClock()
    limiter = RateLimiter(3, 60, clock)
    assert [limiter.hit("a") for _ in range(3)] == [None, None, None]
    assert limiter.hit("a") == 60  # blocked; wait for the oldest attempt to expire
    assert limiter.hit("b") is None  # other clients are not affected
    clock.now += 59.5
    assert limiter.hit("a") == 1
    clock.now += 0.5
    assert limiter.hit("a") is None  # the first attempt left the window
    limiter.reset()
    assert [limiter.hit("a") for _ in range(3)] == [None, None, None]


def test_limiter_bounds_memory():
    clock = FakeClock()
    limiter = RateLimiter(1, 10, clock)
    limiter.MAX_KEYS = 5
    for i in range(5):
        limiter.hit(f"ip{i}")
    clock.now += 11  # all expired
    limiter.hit("new")
    assert list(limiter._hits) == ["new"]


def test_parse_setting():
    assert _parse("10/300") == (10, 300.0)


def test_login_is_rate_limited(client, anon):
    wrong = {"email": "tester@example.com", "password": "wrong password!"}
    # The registration of `client` already counted as one attempt from this address.
    for _ in range(auth_limiter.limit - 1):
        assert anon.post("/api/auth/login", json=wrong).status_code == 401
    r = anon.post("/api/auth/login", json={"email": "tester@example.com", "password": PASSWORD})
    assert r.status_code == 429  # even the right password, until the window passes
    assert int(r.headers["Retry-After"]) > 0
    assert r.json()["detail"].startswith("Too many login attempts. Please try again in 5 minutes")
    body = {"email": "new@example.com", "name": "New", "password": PASSWORD}
    assert anon.post("/api/auth/register", json=body).status_code == 429
    # Logged-in use of the app is not limited.
    assert client.get("/api/groups").status_code == 200


@pytest.mark.parametrize("path", ["/", "/api/groups", "/api/auth/me", "/static/app.js"])
def test_security_headers(client, path):
    r = client.get(path)
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    csp = r.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-inline" not in csp


def test_api_responses_are_not_cached(client):
    assert client.get("/api/groups").headers["Cache-Control"] == "no-store"
    assert "no-store" not in client.get("/static/app.js").headers.get("Cache-Control", "")


def test_docs_keep_working_without_strict_csp(anon):
    r = anon.get("/docs")
    assert r.status_code == 200
    assert "Content-Security-Policy" not in r.headers
    assert r.headers["X-Frame-Options"] == "DENY"


def test_error_responses_have_headers(anon):
    r = anon.get("/api/groups")
    assert r.status_code == 401 and r.headers["X-Content-Type-Options"] == "nosniff"
