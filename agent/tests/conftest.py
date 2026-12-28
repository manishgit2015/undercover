from contextlib import nullcontext
from itertools import count

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from agent import checkpoints, tools
from agent import lock as run_lock
from backend.main import app
from backend.tests.conftest import asked, client, database, keys, told

__all__ = ["asked", "client", "database", "keys", "told"]


@pytest.fixture(autouse=True)
def backend(database, monkeypatch):
    """Send the agent's requests to the test backend. All of a test's requests go to
    one running backend, as they do outside the tests, so they wait their turns
    together."""
    with TestClient(app) as running:
        monkeypatch.setattr(tools, "backend", lambda: nullcontext(running))
        yield


@pytest.fixture(autouse=True)
def saved(monkeypatch):
    """Give every test its own saved progress."""
    monkeypatch.setattr(checkpoints, "memory", InMemorySaver())


@pytest.fixture(autouse=True)
def lock(monkeypatch):
    """Let a run go in a test while a real agent is running. Port 0 is any free
    port."""
    monkeypatch.setattr(run_lock, "LOCK_PORT", 0)


@pytest.fixture
def tool_calls():
    """Build a model's reply that asks for several tools at once."""
    numbers = count(1)

    def reply(*calls):
        return AIMessage(
            content="",
            tool_calls=[
                {"name": name, "args": args, "id": f"call-{next(numbers)}"}
                for name, args in calls
            ],
        )

    return reply
