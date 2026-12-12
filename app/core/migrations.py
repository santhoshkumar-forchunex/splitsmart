"""Run Alembic migrations at startup.

A database created before migrations existed (the first version of the app used `create_all`)
has tables but no `alembic_version` table. It is stamped as revision 0001, the initial schema,
and then upgraded, so its data is kept.
"""

import logging
from functools import cache

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, inspect

from app.config import PROJECT_ROOT

log = logging.getLogger("splitsmart.migrations")

ROOT = PROJECT_ROOT
# The schema of databases made before migrations were introduced (tables, no alembic_version).
INITIAL_REVISION = "0001"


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
                log.info("Database without migration history: stamping revision %s first", INITIAL_REVISION)
                command.stamp(cfg, INITIAL_REVISION)
            command.upgrade(cfg, "head")
        revision = current_revision(engine)
    finally:
        engine.dispose()
    log.info("Database schema at revision %s", revision)
    return revision
