import asyncio

import pytest
from fastapi.testclient import TestClient

from backend import auth, common, judge, main
from backend.database import MAX_CONNECTIONS, open_sqlite
from backend.main import app
from backend.models import JudgedGrade
from backend.seed import seed
from backend.tests.sign_in import DANA, PROJECT, headers, public_keys

# Settings that would send a test to a real service.
REAL_SERVICES = (
    "DATABASE_URL",
    "UNDERCOVER_AGENT",
    "MODEL_NAME",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "LANGFUSE_BASE_URL",
)


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    """Give every test its own freshly seeded database, and its own turns at it,
    because each test runs the backend on an event loop of its own."""
    monkeypatch.setattr(common, "turns", asyncio.Semaphore(MAX_CONNECTIONS))
    for name in REAL_SERVICES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VITE_SUPABASE_URL", PROJECT)
    path = tmp_path / "undercover.db"
    monkeypatch.setenv("UNDERCOVER_DB", str(path))
    seed(open_sqlite(path))
    return path


@pytest.fixture(autouse=True)
def told(monkeypatch):
    """Keep the claims the agent is told about, rather than calling it."""
    claim_ids = []
    monkeypatch.setattr(main, "tell_agent", claim_ids.append)
    return claim_ids


@pytest.fixture(autouse=True)
def asked(monkeypatch):
    """Grade every explanation a B, rather than calling the judge, and keep what it's
    asked."""
    states = []

    def ask(state):
        states.append(state)
        return JudgedGrade(
            score=1.9, letter="B", same_grounds=0.8, same_section=0.4, cost=0.0001
        )

    monkeypatch.setattr(judge, "ask", ask)
    return states


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    """Serve a key of the tests' own in place of Supabase's."""
    auth.public_keys.cache_clear()
    monkeypatch.setattr(auth.jwt.PyJWKClient, "fetch_data", lambda _: public_keys())


@pytest.fixture
def client():
    """The backend, with Dana Whitfield signed in."""
    return TestClient(app, headers=headers(DANA))
