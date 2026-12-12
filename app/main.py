"""FastAPI application: API routers plus the single-page frontend from /static."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import middleware
from app.database import DB_PATH
from app.migrations import run_migrations
from app.ratelimit import auth_limiter
from app.routes import activity, auth, demo, expenses, groups, reports, settlements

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
middleware.install(app)

for module in (auth, groups, expenses, settlements, reports, activity, demo):
    app.include_router(module.router)


@app.get("/api/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
