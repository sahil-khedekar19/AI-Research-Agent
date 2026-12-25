"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.config import get_settings
from app.database.session import initialize_database
from app.utils.logging import configure_logging

configure_logging()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize persistent storage before serving requests."""
    initialize_database()
    yield


app = FastAPI(
    title=get_settings().app_name,
    description="Evidence-aware, multi-source research assistant.",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/")
def root() -> dict[str, str]:
    """Provide a simple service landing response."""
    return {"name": get_settings().app_name, "docs": "/docs", "health": "/api/health"}
