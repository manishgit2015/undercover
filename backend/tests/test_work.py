"""The cost and time of the agent's work, recorded one piece of work at a time."""

import pytest

from backend.tests.test_workflow import start


def pick_up(client, claim_id="CLM-1001", run_id=None):
    return client.post(f"/api/claims/{claim_id}/work", json={"run_id": run_id})


def call_model(client, work_id, cost: float | None = 0.00047561234, seconds=2.5):
    body = {"input_tokens": 4321, "output_tokens": 87, "cost": cost, "seconds": seconds}
    return client.post(f"/api/work/{work_id}/model-calls", json=body)


def put_down(client, work_id, seconds=12.25):
    return client.post(f"/api/work/{work_id}/finish", json={"seconds": seconds})


def test_work_on_a_claim_is_recorded_on_its_thread(client):
    start(client, "CLM-1001")
    work = pick_up(client).json()
    assert work.pop("started_at")
    assert work == {
        "work_id": 1,
        "claim_id": "CLM-1001",
        "run_id": None,
        "thread_id": "t-1",
        "seconds": None,
    }
    call = call_model(client, 1).json()
    assert call == {
        "call_id": 1,
        "work_id": 1,
        "input_tokens": 4321,
        "output_tokens": 87,
        "cost": 0.00047561234,
        "seconds": 2.5,
    }
    assert call_model(client, 1, cost=None).json()["cost"] is None
    assert put_down(client, 1).json()["seconds"] == 12.25


def test_work_is_recorded_with_its_run(client):
    start(client, "CLM-1001")
    body = {"agents": 3, "model": "m", "reasoning_effort": "low"}
    run_id = client.post("/api/dispatches", json=body).json()["run_id"]
    assert pick_up(client, run_id=run_id).json()["run_id"] == run_id


def test_work_needs_a_started_claim_and_a_known_run(client):
    assert pick_up(client).status_code == 409
    assert pick_up(client, "CLM-9999").status_code == 404
    start(client, "CLM-1001")
    assert pick_up(client, run_id=99).status_code == 404
    assert call_model(client, 99).status_code == 404
    assert put_down(client, 99).status_code == 404


@pytest.mark.parametrize("value", [-1, "x"])
def test_a_cost_or_a_time_that_makes_no_sense_is_refused(client, value):
    start(client, "CLM-1001")
    pick_up(client)
    assert call_model(client, 1, cost=value).status_code == 422
    assert call_model(client, 1, seconds=value).status_code == 422
    assert put_down(client, 1, seconds=value).status_code == 422
