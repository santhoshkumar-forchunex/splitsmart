"""Health/readiness and request logging (Level 2 upgrade 6)."""

import logging

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import app
from app.migrations import head_revision


def test_health_reports_database_and_schema(anon, engine):
    r = anon.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "schema": None, "expected_schema": head_revision()}
    # With an Alembic-managed schema the revision is reported.
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version VALUES (:v)"), {"v": head_revision()})
    r = anon.get("/api/health")
    assert r.status_code == 200 and r.json()["schema"] == head_revision()


def test_health_is_503_when_schema_is_behind(anon, engine):
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version VALUES ('0001')"))
    r = anon.get("/api/health")
    assert r.status_code == 503
    assert r.json()["status"] == "error" and r.json()["schema"] == "0001"


def test_health_is_503_when_database_fails(anon, engine):
    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("disk I/O error"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    r = anon.get("/api/health")
    assert r.status_code == 503
    assert r.json()["status"] == "error" and r.json()["database"] == "unavailable"


@pytest.fixture()
def request_logs(caplog):
    logger = logging.getLogger("splitsmart.request")
    logger.addHandler(caplog.handler)  # the "splitsmart" logger does not propagate to the root
    caplog.set_level(logging.INFO, logger="splitsmart.request")
    yield caplog
    logger.removeHandler(caplog.handler)


def test_requests_are_logged_with_an_id(client, request_logs):
    r = client.get("/api/groups?secret=do-not-log")
    request_id = r.headers["X-Request-ID"]
    assert len(request_id) == 32
    line = request_logs.records[-1].getMessage()
    assert line.startswith("GET /api/groups 200 ") and line.endswith(request_id)
    assert "secret" not in line  # no query strings in the log


def test_safe_incoming_request_id_is_kept(client):
    assert client.get("/api/groups", headers={"X-Request-ID": "trace-123.a_b"}).headers["X-Request-ID"] == (
        "trace-123.a_b"
    )
    unsafe = client.get("/api/groups", headers={"X-Request-ID": "bad id\nwith newline"})
    assert unsafe.headers["X-Request-ID"] != "bad id\nwith newline" and len(unsafe.headers["X-Request-ID"]) == 32


def test_passwords_never_reach_the_log(anon, request_logs):
    anon.post("/api/auth/register", json={"email": "p@example.com", "name": "P", "password": "hunter2-secret"})
    text_logged = " ".join(r.getMessage() for r in request_logs.records)
    assert "POST /api/auth/register 201" in text_logged and "hunter2" not in text_logged


def test_server_errors_are_logged(anon, request_logs):
    def boom():
        raise RuntimeError("boom")

    app.dependency_overrides[get_db] = boom
    from fastapi.testclient import TestClient

    with TestClient(app, raise_server_exceptions=False) as c:
        assert c.get("/api/health").status_code == 500
    assert any(r.levelno >= logging.WARNING and " 500 " in r.getMessage() for r in request_logs.records)
