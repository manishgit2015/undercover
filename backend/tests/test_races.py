"""Two requests that change the same claim at once: one change happens. The other
request gets 409, or the claim as it stands when it asked for the same thing."""

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.database import engine, seed
from backend.tests.test_runs import finish, start_run, write
from backend.tests.test_workflow import (
    approved,
    decide,
    fail,
    held,
    pay,
    sign_off,
    start,
)


@pytest.fixture
def race(monkeypatch):
    """Make the next request read its claim, or its run, then let a competing
    request run to the end before the first one carries on with what it read."""
    results = []

    def arrange(competitor, reads="find_claim"):
        original = getattr(main, reads)
        pending = [competitor]

        def find(db, record_id):
            row = original(db, record_id)
            if pending:
                results.append(pending.pop()(TestClient(main.app)))
            return row

        monkeypatch.setattr(main, reads, find)
        return results

    return arrange


@pytest.fixture
def late():
    """The request that loses the race, with server errors returned as 500s."""
    return TestClient(main.app, raise_server_exceptions=False)


def test_two_starts_at_once(client, race, late):
    """A start changes the claim before it reads it, so the first to ask wins."""
    lost = race(
        lambda other: other.post(
            "/api/claims/CLM-1001/start", json={"thread_id": "second"}
        )
    )
    response = late.post("/api/claims/CLM-1001/start", json={"thread_id": "first"})
    assert response.status_code == 200
    assert lost[0].status_code == 409
    assert client.get("/api/claims/CLM-1001").json()["thread_id"] == "first"


def test_two_decisions_at_once(client, race, late):
    start(client, "CLM-1001")
    body = {"decision": "decline", "payout": 0, "section": "S", "reason": "R."}
    won = race(lambda other: other.post("/api/claims/CLM-1001/decision", json=body))
    approval = body | {"decision": "approve", "payout": 420.0}
    response = late.post("/api/claims/CLM-1001/decision", json=approval)
    assert won[0].status_code == 200
    assert response.status_code == 409
    assert client.get("/api/claims/CLM-1001").json()["decision"]["decision"] == (
        "decline"
    )


def test_two_payments_at_once(client, race, late):
    approved(client, "CLM-1001")
    won = race(lambda other: pay(other, "CLM-1001", 420.0))
    response = pay(late, "CLM-1001", 420.0)
    assert won[0].status_code == 200
    assert (response.status_code, response.json()) == (200, won[0].json())


def test_a_payment_as_the_database_is_reseeded(client, race, late):
    approved(client, "CLM-1001")
    race(lambda _: seed(engine()))
    assert pay(late, "CLM-1001", 420.0).status_code == 409
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["payment"]) == ("waiting", None)


def test_a_to_do_list_written_as_its_run_finishes(client, race, late):
    run_id = start_run(client).json()["run_id"]
    won = race(lambda other: finish(other, run_id), reads="find_run")
    assert write(late, run_id, ("CLM-1001", "to_do")).status_code == 409
    assert won[0].status_code == 200
    assert client.get("/api/runs/latest").json()["todos"] == []


def test_the_same_decision_twice_at_once(client, race, late):
    start(client, "CLM-1001")
    won = race(lambda other: decide(other, "CLM-1001", "approve", 420.0))
    response = decide(late, "CLM-1001", "approve", 420.0)
    assert won[0].status_code == 200
    assert (response.status_code, response.json()) == (200, won[0].json())


def test_two_sign_offs_at_once(client, race, late):
    held(client, "CLM-1002")
    won = race(lambda other: sign_off(other, "CLM-1002", "HND-01"))
    response = sign_off(late, "CLM-1002", "HND-02")
    assert won[0].status_code == 200
    assert response.status_code == 409
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["sign_off"]["signed_off_by"] == "Dana Whitfield"


def test_two_failures_at_once(client, race, late):
    start(client, "CLM-1001")
    won = race(lambda other: fail(other, "CLM-1001", "First"))
    assert fail(late, "CLM-1001", "Second").status_code == 409
    assert won[0].status_code == 200
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["failures"], claim["failure"]) == (
        "waiting",
        1,
        "First",
    )
