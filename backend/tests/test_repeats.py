"""Operations that add a row for each request: sent twice, and many times at once."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.database import claims, engine, model_calls, run_claims, runs, steps, work
from backend.main import app
from backend.tests.test_runs import create as create_dispatch
from backend.tests.test_work import call_model, pick_up
from backend.tests.test_workflow import start

AT_ONCE = 8


@pytest.fixture
def client():
    """One event loop for all the requests, as on the server."""
    with TestClient(app) as running:
        yield running


def count(table) -> int:
    with engine().connect() as db:
        return db.execute(select(func.count()).select_from(table)).scalar_one()


def create_evaluation(client):
    body = {
        "agents": 3,
        "model": "stub-model",
        "reasoning_effort": "low",
        "claim_set": "evaluation",
        "tiny": True,
    }
    return client.post("/api/evaluations", json=body)


def record_step(client):
    body = {"kind": "message", "content": "Hello"}
    return client.post("/api/claims/CLM-1001/steps", json=body)


@pytest.fixture
def started(client):
    """A claim that the agent has picked up."""
    start(client, "CLM-1001")
    pick_up(client)


def send_twice_then_at_once(send):
    """Send a request twice, then many times at once. All of them succeed."""
    replies = [send(), send()]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        replies += pool.map(lambda _: send(), range(AT_ONCE))
    assert [reply.status_code for reply in replies] == [200] * len(replies)
    return [reply.json() for reply in replies]


@pytest.mark.parametrize(
    ("send", "table"),
    [
        (record_step, steps),
        (pick_up, work),
        (lambda client: call_model(client, 1), model_calls),
    ],
    ids=["record_step", "start_work", "record_model_call"],
)
def test_each_request_adds_its_own_row(client, started, send, table):
    before = count(table)
    send_twice_then_at_once(lambda: send(client))
    assert count(table) == before + 2 + AT_ONCE


@pytest.mark.parametrize(
    ("create", "size"),
    [(create_dispatch, 0), (create_evaluation, 5)],
    ids=["create_dispatch", "create_evaluation"],
)
def test_only_the_last_run_created_is_running(client, create, size):
    queue = count(claims)
    created = send_twice_then_at_once(lambda: create(client))
    run_ids = {run["run_id"] for run in created}
    assert len(run_ids) == len(created)
    assert count(claims) - queue == count(run_claims) == size * len(created)
    with engine().connect() as db:
        running = select(runs.c.run_id).where(runs.c.status == "running")
        assert db.execute(running).scalars().all() == [max(run_ids)]
