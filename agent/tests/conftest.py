import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from agent import __main__ as cli
from agent import checkpoints, tools
from backend.main import app
from backend.tests.conftest import client, database, told

__all__ = ["client", "database", "told"]


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    """Send the agent's requests to the test backend."""
    monkeypatch.setattr(tools, "backend", lambda: TestClient(app))


@pytest.fixture(autouse=True)
def saved(monkeypatch):
    """Give every test its own saved progress."""
    monkeypatch.setattr(checkpoints, "memory", InMemorySaver())


@pytest.fixture(autouse=True)
def lock(monkeypatch):
    """Let the command run in a test while a real agent is running. Port 0 is any
    free port."""
    monkeypatch.setattr(cli, "LOCK_PORT", 0)
