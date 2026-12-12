"""Test fixtures: every test gets a fresh in-memory database and a TestClient."""

import os

os.environ.setdefault("SPLITSMART_DB", ":memory:")  # never touch the real database file
os.environ.setdefault("SPLITSMART_SKIP_MIGRATIONS", "1")  # tests use create_all on a fresh DB

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db, make_engine
from app.main import app


@pytest.fixture()
def client():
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
    with TestClient(app) as test_client:
        test_client.engine = engine  # lets tests count SQL queries
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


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
