"""Alembic environment. Used by app/core/migrations.py at startup and by the `alembic` CLI."""

from alembic import context
from sqlalchemy import create_engine

from app.config import DB_PATH
from app.models import Base

config = context.config
target_metadata = Base.metadata


def _configure_and_run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,  # SQLite can only ALTER tables by copying them
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


connection = config.attributes.get("connection")
if connection is not None:
    _configure_and_run(connection)
else:  # CLI usage: alembic upgrade head
    engine = create_engine(config.get_main_option("sqlalchemy.url") or f"sqlite:///{DB_PATH}")
    with engine.begin() as conn:
        _configure_and_run(conn)
