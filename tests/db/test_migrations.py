"""Migrations: fresh databases, databases from before migrations existed, round trips, schema equality."""

import sqlite3

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.core.migrations import INITIAL_REVISION, head_revision, run_migrations
from app.models import Base


def schema_diff(url):
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            return compare_metadata(MigrationContext.configure(conn), Base.metadata)
    finally:
        engine.dispose()


def test_fresh_database_matches_models(tmp_path):
    url = f"sqlite:///{tmp_path / 'fresh.db'}"
    assert run_migrations(url) == head_revision()
    assert schema_diff(url) == []


def test_migrations_are_idempotent(tmp_path):
    url = f"sqlite:///{tmp_path / 'twice.db'}"
    run_migrations(url)
    assert run_migrations(url) == head_revision()


def _pre_migration_database(path):
    """Build a database like the first version of the app made it (create_all, no alembic_version)."""
    url = f"sqlite:///{path}"
    engine = create_engine(url)
    from alembic import command

    from app.core.migrations import alembic_config

    with engine.begin() as conn:
        cfg = alembic_config()
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, INITIAL_REVISION)
    engine.dispose()
    con = sqlite3.connect(path)
    con.execute("DROP TABLE alembic_version")
    con.executescript(
        """
        INSERT INTO groups (id, name, currency, is_demo, created_at) VALUES (1, 'Old trip', 'INR', 0, '2026-01-01');
        INSERT INTO members (id, group_id, name) VALUES (1, 1, 'Ann'), (2, 1, 'Bob');
        INSERT INTO expenses (id, group_id, description, amount_cents, payer_id, date, category, split_type, created_at)
            VALUES (1, 1, 'Taxi', 1000, 1, '2026-01-02', 'travel', 'equal', '2026-01-02');
        INSERT INTO expense_shares (expense_id, member_id, share_cents) VALUES (1, 1, 500), (1, 2, 500);
        INSERT INTO settlements (group_id, from_member_id, to_member_id, amount_cents, date, note)
            VALUES (1, 2, 1, 200, '2026-01-03', '');
        """
    )
    con.commit()
    con.close()
    return url


def test_pre_migration_database_is_upgraded_and_keeps_data(tmp_path):
    path = tmp_path / "pre_migration.db"
    url = _pre_migration_database(path)
    assert "alembic_version" not in inspect(create_engine(url)).get_table_names()
    assert run_migrations(url) == head_revision()
    assert schema_diff(url) == []
    con = sqlite3.connect(path)
    assert con.execute("SELECT name FROM groups").fetchall() == [("Old trip",)]
    assert con.execute("SELECT COUNT(*) FROM members").fetchone() == (2,)
    assert con.execute("SELECT SUM(share_cents) FROM expense_shares").fetchone() == (1000,)
    # Payments recorded before confirmation existed were already counted, so they arrive as confirmed.
    assert con.execute("SELECT amount_cents, status FROM settlements").fetchone() == (200, "confirmed")
    con.close()


def test_downgrade_and_upgrade_again(tmp_path):
    """Every migration can be undone and redone without losing the original data."""
    from alembic import command

    from app.core.migrations import alembic_config

    path = tmp_path / "roundtrip.db"
    url = _pre_migration_database(path)
    run_migrations(url)
    engine = create_engine(url)
    try:
        for target in ("0003", "0002", INITIAL_REVISION):
            with engine.begin() as conn:
                cfg = alembic_config()
                cfg.attributes["connection"] = conn
                command.downgrade(cfg, target)
        tables = set(inspect(engine).get_table_names())
        assert {"users", "sessions", "group_access", "activity"}.isdisjoint(tables)
        assert "status" not in {c["name"] for c in inspect(engine).get_columns("settlements")}
    finally:
        engine.dispose()
    assert run_migrations(url) == head_revision()
    assert schema_diff(url) == []
    con = sqlite3.connect(path)
    assert con.execute("SELECT amount_cents, status FROM settlements").fetchone() == (200, "confirmed")
    assert con.execute("SELECT SUM(share_cents) FROM expense_shares").fetchone() == (1000,)
    con.close()
