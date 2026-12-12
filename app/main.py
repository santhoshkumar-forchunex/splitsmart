"""FastAPI application: API routers plus the single-page frontend from /static."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import Base, engine
from app.routes import demo, expenses, groups, reports, settlements

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="SplitSmart",
    description="Smart trip expense splitter: record shared expenses and settle up "
    "with the fewest payments.",
    version="1.0.0",
    lifespan=lifespan,
)

for module in (groups, expenses, settlements, reports, demo):
    app.include_router(module.router)


@app.get("/api/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
