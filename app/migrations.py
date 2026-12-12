"""Run Alembic migrations at startup, including databases created by Level 1.

Level 1 created its tables with `create_all` and has no `alembic_version` table. Such a database
is stamped as revision 0001 (the Level 1 schema) and then upgraded, so existing data is kept.
"""

import logging
from functools import cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, inspect

log = logging.getLogger("splitsmart.migrations")

ROOT = Path(__file__).resolve().parent.parent
LEVEL1_REVISION = "0001"


def alembic_config() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    return cfg


@cache  # the migration files do not change while the app runs
def head_revision() -> str:
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def run_migrations(url: str) -> str:
    """Bring the database at `url` to the latest schema and return the revision.

    Uses its own engine without the foreign-key pragma: SQLite batch migrations copy and
    rename tables, which must not trigger foreign-key checks halfway through.
    """
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            tables = set(inspect(conn).get_table_names())
            cfg = alembic_config()
            cfg.attributes["connection"] = conn
            if "alembic_version" not in tables and "groups" in tables:
                log.info("Level 1 database found: stamping revision %s before upgrading", LEVEL1_REVISION)
                command.stamp(cfg, LEVEL1_REVISION)
            command.upgrade(cfg, "head")
        revision = current_revision(engine)
    finally:
        engine.dispose()
    log.info("Database schema at revision %s", revision)
    return revision
