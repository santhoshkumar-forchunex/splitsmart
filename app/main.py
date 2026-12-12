"""FastAPI application: API routers plus the single-page frontend from /static."""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import middleware
from app.database import DB_PATH, DbSession
from app.migrations import head_revision, run_migrations
from app.ratelimit import auth_limiter
from app.routes import activity, auth, demo, expenses, groups, reports, settlements

log = logging.getLogger("splitsmart")
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Tests build their own in-memory schema and set SPLITSMART_SKIP_MIGRATIONS=1.
    if not os.environ.get("SPLITSMART_SKIP_MIGRATIONS"):
        run_migrations(f"sqlite:///{DB_PATH}")
    yield


app = FastAPI(
    title="SplitSmart",
    description="Smart trip expense splitter: record shared expenses and settle up with the fewest payments.",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.reset_rate_limits = auth_limiter.reset  # used by the tests
middleware.configure_logging()
middleware.install(app)

for module in (auth, groups, expenses, settlements, reports, activity, demo):
    app.include_router(module.router)


@app.get("/api/health", tags=["meta"])
def health(db: DbSession, response: Response) -> dict[str, str | None]:
    """Readiness: the database answers and its schema is the one this code expects.

    200 when ready, 503 otherwise (a load balancer or uptime check can act on the status code).
    """
    expected = head_revision()
    result: dict[str, str | None] = {"status": "ok", "database": "ok", "schema": None, "expected_schema": expected}
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        log.exception("Health check: database unavailable")
        response.status_code = 503
        return result | {"status": "error", "database": "unavailable"}
    try:
        result["schema"] = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except SQLAlchemyError:
        result["schema"] = None  # tests build the schema without Alembic
    if result["schema"] is not None and result["schema"] != expected:
        response.status_code = 503
        result["status"] = "error"
    return result


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
