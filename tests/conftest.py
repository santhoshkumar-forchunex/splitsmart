"""Test fixtures: every test gets a fresh in-memory database and logged-in TestClients."""

import os

os.environ.setdefault("SPLITSMART_DB", ":memory:")  # never touch the real database file
os.environ.setdefault("SPLITSMART_SKIP_MIGRATIONS", "1")  # tests use create_all on a fresh DB
os.environ.setdefault("SPLITSMART_FAST_HASH", "1")  # cheaper scrypt for speed (parameters are stored per hash)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db, make_engine
from app.main import app

PASSWORD = "correct horse battery"


@pytest.fixture()
def engine():
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    reset = getattr(app.state, "reset_rate_limits", None)
    if reset:
        reset()
    yield engine
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def make_client(engine):
    """Factory: make_client("ann@example.com") -> a TestClient logged in as a new user."""
    clients = []

    def _make(email=None, name="Tester", login=True):
        test_client = TestClient(app)
        test_client.__enter__()
        clients.append(test_client)
        test_client.engine = engine  # lets tests count SQL queries
        if login:
            body = {"email": email or f"user{len(clients)}@example.com", "name": name, "password": PASSWORD}
            r = test_client.post("/api/auth/register", json=body)
            assert r.status_code == 201, r.text
            test_client.user = r.json()["user"]
        return test_client

    yield _make
    for test_client in clients:
        test_client.__exit__(None, None, None)


@pytest.fixture()
def client(make_client):
    """A TestClient logged in as tester@example.com."""
    return make_client("tester@example.com", "Tester")


@pytest.fixture()
def other_client(make_client):
    """A second, unrelated user with their own session."""
    return make_client("other@example.com", "Other")


@pytest.fixture()
def anon(make_client):
    """A TestClient without a login."""
    return make_client(login=False)


@pytest.fixture()
def trip(client):
    """A group with four members: Asha, Ben, Chen, Dev (ids in that order)."""
    group = client.post(
        "/api/groups", json={"name": "Test trip", "currency": "eur", "members": ["Asha", "Ben", "Chen", "Dev"]}
    ).json()
    ids = {m["name"]: m["id"] for m in group["members"]}
    return {"id": group["id"], "ids": ids, "group": group}


def expense(payer, amount, splits, split_type="equal", **extra):
    """Build an expense request body."""
    body = {
        "description": extra.pop("description", "Test expense"),
        "amount": amount,
        "payer_id": payer,
        "date": extra.pop("date", "2026-01-10"),
        "category": extra.pop("category", "food"),
        "split_type": split_type,
        "splits": splits,
    }
    body.update(extra)
    return body
