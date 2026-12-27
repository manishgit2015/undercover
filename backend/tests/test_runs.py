"""Dispatches: their records, what they cost and what became of their claims."""

import sqlite3
from contextlib import closing
from threading import Thread

import pytest

from backend import runs
from backend.database import engine
from backend.seed import seed
from backend.tests.test_work import call_model, pick_up, put_down
from backend.tests.test_workflow import (
    approved,
    declined,
    held,
    left,
    paid,
    sign_off,
    start,
)


def create(client, agents: int | None = 3, model="stub-model", effort="low"):
    body = {"agents": agents, "model": model, "reasoning_effort": effort}
    return client.post("/api/dispatches", json=body)


def give(client, run_id, *claim_ids):
    body = {"claim_ids": claim_ids}
    return client.post(f"/api/runs/{run_id}/claims", json=body)


def finish(client, run_id):
    return client.post(f"/api/runs/{run_id}/finish")


def latest(client):
    return client.get("/api/dispatches/latest").json()


def spend(client, claim_id, run_id, seconds, *costs):
    """Record a piece of work in a run, with a model call for each cost."""
    work_id = pick_up(client, claim_id, run_id).json()["work_id"]
    for cost in costs:
        call_model(client, work_id, cost)
    put_down(client, work_id, seconds)


def test_no_dispatch_yet(client):
    response = client.get("/api/dispatches/latest")
    assert (response.status_code, response.json()["detail"]) == (404, "No dispatch yet")


def test_create_a_dispatch(client):
    run = create(client, 25, "openai/gpt-6-luna").json()
    assert run.pop("started_at")
    assert run == {
        "run_id": 1,
        "agents": 25,
        "model": "openai/gpt-6-luna",
        "reasoning_effort": "low",
        "status": "running",
        "finished_at": None,
        "seconds": None,
    }
    shown = latest(client)
    assert {name: shown[name] for name in run} == run
    assert (shown["claims"], shown["cost"]) == ([], None)


@pytest.mark.parametrize("agents", [0, 26, None, 2.5])
def test_a_dispatch_has_from_1_to_25_agents(client, agents):
    assert create(client, agents).status_code == 422
    assert client.get("/api/dispatches/latest").status_code == 404


def test_a_dispatch_shows_its_claims_in_order(client):
    run_id = create(client).json()["run_id"]
    assert give(client, run_id, "CLM-1003", "CLM-1001").status_code == 200
    start(client, "CLM-1001")
    claims = latest(client)["claims"]
    assert [(c["claim_id"], c["status"]) for c in claims] == [
        ("CLM-1003", "waiting"),
        ("CLM-1001", "in_progress"),
    ]
    assert claims[1] == {
        "claim_id": "CLM-1001",
        "customer_name": "Maya Patel",
        "status": "in_progress",
        "decision": None,
        "payout": None,
        "failures": 0,
        "cost": None,
        "tokens": None,
        "seconds": None,
    }


def test_the_summary_comes_from_the_records(client):
    ids = [f"CLM-{number}" for number in range(1001, 1009)]
    run_id = create(client).json()["run_id"]
    give(client, run_id, *ids)
    paid(client, ids[0])
    approved(client, ids[1])
    held(client, ids[2])
    held(client, ids[3])
    sign_off(client, ids[3], "HND-01")
    declined(client, ids[4])
    left(client, ids[5])
    start(client, ids[6])
    assert latest(client)["summary"] == {
        "approved": 4,
        "declined": 1,
        "referred": 0,
        "waiting_for_sign_off": [{"claim_id": "CLM-1003", "payout": 1350.0}],
        "left_for_handler": ["CLM-1006"],
        "in_progress": ["CLM-1007"],
        "waiting": ["CLM-1008"],
    }


def test_each_run_has_its_own_cost_and_time(client):
    """Two tries of one claim in the first dispatch, one in the second, and one in
    no run at all."""
    start(client, "CLM-1001")
    first = create(client).json()["run_id"]
    give(client, first, "CLM-1001", "CLM-1002")
    spend(client, "CLM-1001", first, 10.5, 0.001, 0.002)
    spend(client, "CLM-1001", first, 4.5, 0.004)
    spend(client, "CLM-1001", None, 100, 5.0)
    run = latest(client)
    one, two = run["claims"]
    assert (one["cost"], one["seconds"]) == (pytest.approx(0.007), 15.0)
    assert one["tokens"] == 3 * (4321 + 87)
    assert (two["cost"], two["seconds"]) == (None, None)
    assert run["cost"] == pytest.approx(0.007)
    finish(client, first)

    second = create(client).json()["run_id"]
    give(client, second, "CLM-1001")
    spend(client, "CLM-1001", second, 1, None)
    run = latest(client)
    assert (run["claims"][0]["cost"], run["claims"][0]["seconds"]) == (None, 1.0)
    assert run["cost"] is None


def test_killed_work_has_its_time_up_to_its_last_call(client):
    start(client, "CLM-1001")
    run_id = create(client).json()["run_id"]
    give(client, run_id, "CLM-1001")
    work_id = pick_up(client, run_id=run_id).json()["work_id"]
    call_model(client, work_id, 0.001, seconds=2.5)
    call_model(client, work_id, 0.001, seconds=7.5)
    assert latest(client)["claims"][0]["seconds"] == 7.5


def test_finish_run(client, monkeypatch):
    monkeypatch.setattr(runs, "now", lambda: "2026-12-27T10:00:00+00:00")
    run_id = create(client).json()["run_id"]
    monkeypatch.setattr(runs, "now", lambda: "2026-12-27T10:01:35+00:00")
    run = finish(client, run_id).json()
    assert (run["status"], run["seconds"]) == ("finished", 95.0)
    assert run["finished_at"] == "2026-12-27T10:01:35+00:00"
    assert latest(client)["seconds"] == 95.0
    assert finish(client, run_id).status_code == 409
    assert finish(client, 99).status_code == 404


def test_a_run_takes_claims_only_while_it_runs(client):
    run_id = create(client).json()["run_id"]
    unknown = give(client, run_id, "CLM-1001", "CLM-9999")
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "Claim CLM-9999 not found"
    assert latest(client)["claims"] == []
    assert give(client, 99, "CLM-1001").status_code == 404
    finish(client, run_id)
    assert give(client, run_id, "CLM-1001").status_code == 409


def test_a_new_run_marks_the_one_that_stopped_and_leaves_its_claim(client):
    first = create(client).json()["run_id"]
    give(client, first, "CLM-1001")
    start(client, "CLM-1001")
    second = create(client).json()["run_id"]
    assert latest(client)["run_id"] == second
    assert finish(client, first).status_code == 409
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["failures"], claim["thread_id"]) == (
        "in_progress",
        0,
        "t-1",
    )


def test_stop_runs_marks_what_is_still_running(client):
    first = create(client).json()["run_id"]
    finish(client, first)
    second = create(client).json()["run_id"]
    stopped = client.post("/api/runs/stop").json()
    assert [(r["run_id"], r["status"]) for r in stopped] == [(second, "stopped")]
    assert (latest(client)["status"], latest(client)["seconds"]) == ("stopped", None)
    assert client.post("/api/runs/stop").json() == []


def test_a_seed_drops_the_old_to_do_table(client, database):
    """A database from before the dispatcher has a to-do list for each run."""
    with closing(sqlite3.connect(database)) as db, db:
        db.execute(
            "CREATE TABLE todos (run_id INTEGER REFERENCES runs (run_id), content TEXT)"
        )
        db.execute(
            "INSERT INTO runs (kind, agents, model, reasoning_effort, status,"
            " started_at) VALUES ('dispatch', 1, 'm', 'low', 'running', 't')"
        )
        db.execute("INSERT INTO todos VALUES (1, 'Work CLM-1001')")
    seed(engine())
    with closing(sqlite3.connect(database)) as db:
        tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
    assert "todos" not in tables
    assert {"runs", "run_claims", "work", "model_calls"} <= tables
    assert client.get("/api/dispatches/latest").status_code == 404


def test_a_run_removed_by_a_reseed_is_not_found(client):
    start(client, "CLM-1001")
    run_id = create(client).json()["run_id"]
    work_id = pick_up(client, run_id=run_id).json()["work_id"]
    seed(engine())
    assert call_model(client, work_id).status_code == 404
    assert put_down(client, work_id).status_code == 404
    assert give(client, run_id, "CLM-1001").status_code == 404
    assert finish(client, run_id).status_code == 404
    assert pick_up(client, run_id=run_id).status_code in {404, 409}


def test_a_runs_claims_are_recorded_once(client):
    """The same list again changes nothing, as when a reply was lost."""
    run_id = create(client).json()["run_id"]
    assert give(client, run_id, "CLM-1002", "CLM-1002").status_code == 422
    assert give(client, run_id, "CLM-1002", "CLM-1001").status_code == 200
    assert give(client, run_id, "CLM-1002", "CLM-1001").status_code == 200
    for other in (["CLM-1001", "CLM-1002"], ["CLM-1003"], []):
        response = give(client, run_id, *other)
        assert response.status_code == 409
        assert response.json()["detail"] == f"Run {run_id} already has its claims"
    listed = [claim["claim_id"] for claim in latest(client)["claims"]]
    assert listed == ["CLM-1002", "CLM-1001"]


def test_an_unknown_claim_is_refused_first(client):
    """The refusals come in the order that the specification gives them."""
    run_id = create(client).json()["run_id"]
    assert give(client, run_id, "CLM-9999", "CLM-9999").status_code == 404
    give(client, run_id, "CLM-1001")
    assert give(client, run_id, "CLM-9999").status_code == 404
    finish(client, run_id)
    assert give(client, run_id, "CLM-9999").status_code == 404


@pytest.mark.parametrize(("claim_id", "status"), [("CLM-1001", 200), ("CLM-1002", 409)])
def test_a_runs_claims_recorded_twice_at_once(client, monkeypatch, claim_id, status):
    """A second request arrives when the first has found no claims, and is about to
    record its own. It has to wait, and then finds them."""
    run_id = create(client).json()["run_id"]
    original, late = runs.insert, []
    second = Thread(target=lambda: late.append(give(client, run_id, claim_id)))

    def insert(table):
        monkeypatch.setattr(runs, "insert", original)
        second.start()
        second.join(timeout=1)
        assert late == []
        return original(table)

    monkeypatch.setattr(runs, "insert", insert)
    assert give(client, run_id, "CLM-1001").status_code == 200
    second.join()
    assert late[0].status_code == status
    assert [c["claim_id"] for c in latest(client)["claims"]] == ["CLM-1001"]
