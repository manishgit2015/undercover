import pytest
from fastapi.testclient import TestClient

from backend.database import open_sqlite, seed
from backend.main import app

# Settings that would send a test to a real service.
REAL_SERVICES = (
    "DATABASE_URL",
    "UNDERCOVER_AGENT",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "LANGFUSE_BASE_URL",
)


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    """Give every test its own freshly seeded database."""
    for name in REAL_SERVICES:
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "undercover.db"
    monkeypatch.setenv("UNDERCOVER_DB", str(path))
    seed(open_sqlite(path))
    return path


@pytest.fixture
def client():
    return TestClient(app)
