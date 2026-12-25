"""Shared isolated database and API test fixtures."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEST_DB = Path("data/test_research.db")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["DEMO_MODE"] = "true"

from app.main import app  # noqa: E402
from app.database.session import engine, initialize_database  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    """Reset test tables before every test."""
    TEST_DB.parent.mkdir(parents=True, exist_ok=True)
    from app.database.session import Base

    Base.metadata.drop_all(engine)
    initialize_database()
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client():
    """Return a FastAPI test client."""
    with TestClient(app) as test_client:
        yield test_client
