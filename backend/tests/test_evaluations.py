"""Evaluations: copies of labelled claims, kept apart from the queue, and scored. The
measures are checked against ones worked out by hand, on made-up decisions."""

import json
import re

import pytest
from sqlalchemy import delete, insert, select, update

from backend.database import claims, engine
from backend.evaluations import held_out_claims, labels
from backend.seed import seed
from backend.tests.test_configurations import add_recipe, add_version
from backend.tests.test_runs import create as create_dispatch
from backend.tests.test_runs import finish, give, spend
from backend.tests.test_workflow import decide, pay, sign_off, start

# The agent's decision and payout on each claim, the handler's, whether the decision
# and the whole answer are right, and what a mistake costs.
CASES = {
    "CLM-1001": (("approve", 420.0), ("approve", 420.0), True, True, 0.0),
    "CLM-1002": (("approve", 101.0), ("approve", 100.0), True, True, 1.0),
    "CLM-1003": (("approve", 98.99), ("approve", 100.0), True, False, 1.01),
    "CLM-1004": (("decline", 0), ("approve", 300.0), False, False, 1500.0),
    "CLM-1005": (("decline", 0), ("refer", 0.0), False, False, 1500.0),
    "CLM-1006": (("approve", 250.0), ("decline", 0.0), False, False, 250.0),
    # Held for a sign-off, so never paid, and it still costs its payout.
    "CLM-1007": (("approve", 1200.0), ("refer", 0.0), False, False, 1200.0),
    "CLM-1008": (("refer", 0), ("approve", 80.0), False, False, 50.0),
    # Two claims the agent didn't decide, which count as referrals.
    "CLM-1009": (None, ("refer", 0.0), True, True, 0.0),
    "CLM-1010": (None, ("decline", 0.0), False, False, 50.0),
    "CLM-1011": (("decline", 0), ("decline", 0.0), True, True, 0.0),
    "CLM-1012": (("refer", 0), ("refer", 0.0), True, True, 0.0),
}


def create(client, claim_set="evaluation", tiny=False):
    body = {"agents": 25, "claim_set": claim_set, "tiny": tiny}
    response = client.post("/api/evaluations", json=body)
    assert response.status_code == 200
    return response.json()


def get(client, run_id):
    return client.get(f"/api/evaluations/{run_id}").json()


def queue(client):
    """The queue and every claim in it, in full."""
    listed = client.get("/api/claims").json()
    return listed, [client.get(f"/api/claims/{c['claim_id']}").json() for c in listed]


@pytest.fixture
def made_up():
    """Label only the claims in CASES, with their made-up decisions."""
    with engine().begin() as db:
        db.execute(delete(labels))
        db.execute(
            insert(labels),
            [
                {
                    "claim_id": claim_id,
                    "claim_set": "evaluation",
                    "decision": decision,
                    "payout": payout,
                    "reason": f"Why {claim_id}",
                    "reference": "Section 3",
                    "tiny": False,
                }
                for claim_id, (_, (decision, payout), *_) in CASES.items()
            ],
        )


def play(client):
    """Work an evaluation of the claims in CASES, as the agent would."""
    run_id = create(client)["run_id"]
    for claim_id, (answer, *_) in CASES.items():
        copy = f"{claim_id}-{run_id}"
        start(client, copy)
        # Twelve claims cost $0.0010 and 10 seconds each, and the last one twice that.
        spend(client, copy, run_id, 10, 0.001)
        if claim_id == "CLM-1012":
            spend(client, copy, run_id, 10, 0.001)
        if answer:
            decide(client, copy, *answer)
    return run_id


@pytest.mark.usefixtures("made_up")
def test_the_measures_match_ones_worked_out_by_hand(client):
    run_id = play(client)
    assert get(client, run_id)["measures"] is None  # it's still running
    finish(client, run_id)
    evaluation = get(client, run_id)
    assert evaluation["measures"] == {
        "decision_accuracy": pytest.approx(6 / 12),
        "accuracy": pytest.approx(5 / 12),
        "mistake_cost": 4552.01,
        "straight_through": pytest.approx(8 / 12),
        # Ten at 1.9, and an F for each of the two it didn't decide.
        "grade": pytest.approx(19 / 12),
        "cost_per_claim": pytest.approx(0.013 / 12),
        "seconds_per_claim": pytest.approx(130 / 12),
    }
    assert evaluation["cost"] == pytest.approx(0.013)
    assert evaluation["judge_cost"] == pytest.approx(0.001)
    for claim in evaluation["claims"]:
        answer, handler, matches, right, mistake = CASES[claim["source_id"]]
        assert claim["claim_id"] == f"{claim['source_id']}-{run_id}"
        assert (claim["decision"], claim["payout"]) == (answer or (None, None))
        assert (claim["handler_decision"], claim["handler_payout"]) == handler
        assert (claim["decision_right"], claim["right"]) == (matches, right)
        assert claim["mistake_cost"] == mistake, claim["source_id"]


@pytest.mark.usefixtures("made_up")
def test_a_stopped_evaluation_has_its_claims_and_no_measures(client):
    run_id = play(client)
    client.post("/api/runs/stop")
    stopped = get(client, run_id)
    assert (stopped["status"], stopped["measures"]) == ("stopped", None)
    assert len(stopped["claims"]) == 12
    [listed] = client.get("/api/evaluations").json()
    assert (listed["status"], listed["measures"]) == ("stopped", None)


def test_an_evaluation_leaves_the_queue_as_it_was(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1002", "refer", 0)
    before = queue(client)
    unfinished = client.get("/api/unfinished-claims").json()
    evaluation = create(client)
    for claim_id in evaluation["claim_ids"][:5]:
        start(client, claim_id)
        decide(client, claim_id, "approve", 420.0)
    start(client, evaluation["claim_ids"][5])
    assert queue(client) == before
    assert client.get("/api/unfinished-claims").json() == unfinished
    finish(client, evaluation["run_id"])
    assert queue(client) == before


def test_a_copy_has_its_own_id_in_its_record_and_its_page(client):
    evaluation = create(client)
    run_id = evaluation["run_id"]
    assert len(evaluation["claim_ids"]) == 25
    copy = client.get(f"/api/claims/CLM-1001-{run_id}").json()
    original = client.get("/api/claims/CLM-1001").json()
    assert copy == original | {"claim_id": f"CLM-1001-{run_id}", "run_id": run_id}
    with engine().connect() as db:
        query = select(claims.c.record).where(claims.c.run_id == run_id)
        ids = {record["claim_id"] for record in db.execute(query).scalars()}
    assert ids == set(evaluation["claim_ids"])


def test_copies_are_worked_oldest_submitted_first(client):
    submitted = [
        client.get(f"/api/claims/{claim_id}").json()["submitted_on"]
        for claim_id in create(client)["claim_ids"]
    ]
    assert submitted == sorted(submitted)


@pytest.mark.parametrize("claim_set", ["evaluation", "held_out"])
def test_tiny_is_five_claims_of_either_set(client, claim_set):
    whole = create(client, claim_set)["claim_ids"]
    tiny = create(client, claim_set, tiny=True)["claim_ids"]
    assert (len(whole), len(tiny)) == (25, 5)
    assert {c.rpartition("-")[0] for c in tiny} < {c.rpartition("-")[0] for c in whole}


def test_the_held_out_claims_are_never_in_the_queue(client):
    copies = create(client, "held_out")["claim_ids"]
    with engine().connect() as db:
        held_out = set(db.execute(select(held_out_claims.c.claim_id)).scalars())
    assert {c.rpartition("-")[0] for c in copies} == held_out
    assert not held_out & {c["claim_id"] for c in client.get("/api/claims").json()}
    for claim_id in held_out:
        assert client.get(f"/api/claims/{claim_id}").status_code == 404


def test_nobody_signs_off_a_copy_and_a_held_one_cant_be_paid(client, told):
    copy = create(client)["claim_ids"][0]
    start(client, copy)
    decide(client, copy, "approve", 1350.0)
    refused = sign_off(client, copy)
    assert refused.status_code == 409
    assert refused.json()["detail"] == f"Claim {copy} is an evaluation's copy"
    assert pay(client, copy, 1350.0).status_code == 403
    claim = client.get(f"/api/claims/{copy}").json()
    assert (claim["status"], claim["payment"]) == ("waiting_for_sign_off", None)
    assert told == []


def test_runs_keep_their_costs_and_times_apart(client):
    first, second = create(client), create(client)
    for evaluation, cost in ((first, 0.001), (second, 0.002)):
        copy = evaluation["claim_ids"][0]
        start(client, copy)
        spend(client, copy, evaluation["run_id"], cost * 1000, cost)
    dispatch = create_dispatch(client).json()["run_id"]
    start(client, "CLM-1001")
    give(client, dispatch, "CLM-1001")
    spend(client, "CLM-1001", dispatch, 9, 0.009)

    newest, oldest = client.get("/api/evaluations").json()
    assert [newest["run_id"], oldest["run_id"]] == [second["run_id"], first["run_id"]]
    assert (oldest["cost"], newest["cost"]) == (0.001, 0.002)
    assert get(client, first["run_id"])["claims"][0]["seconds"] == 1.0
    latest = client.get("/api/dispatches/latest").json()
    assert (latest["run_id"], latest["cost"]) == (dispatch, 0.009)


def test_the_scoreboard_lists_what_each_evaluation_was(client):
    create(client, "held_out", tiny=True)
    [listed] = client.get("/api/evaluations").json()
    assert listed.pop("started_at")
    assert listed == {
        "run_id": 1,
        "agents": 25,
        "round_id": None,
        "version": 1,
        "model": "openai/gpt-6-luna",
        "reasoning_effort": "low",
        "claim_set": "held_out",
        "tiny": True,
        "status": "running",
        "finished_at": None,
        "seconds": None,
        "cost": None,
        "judge_cost": None,
        "measures": None,
    }


def test_an_evaluation_with_no_reported_cost_has_none(client):
    evaluation = create(client, tiny=True)
    finish(client, evaluation["run_id"])
    measures = get(client, evaluation["run_id"])["measures"]
    assert (measures["cost_per_claim"], measures["seconds_per_claim"]) == (None, None)


def test_only_an_evaluation_is_found_on_the_scoreboard(client):
    run_id = create_dispatch(client).json()["run_id"]
    assert client.get("/api/evaluations").json() == []
    for unknown in (run_id, 99):
        assert client.get(f"/api/evaluations/{unknown}").status_code == 404


def test_a_reseed_empties_the_scoreboard(client):
    create(client)
    seed(engine())
    assert client.get("/api/evaluations").json() == []
    assert len(client.get("/api/claims").json()) == 25


def test_only_the_scoreboard_and_the_improver_read_the_labels(client):
    """Every other read is the same after the labels change, for a copy too."""
    evaluation = create(client)
    copy = evaluation["claim_ids"][0]
    start(client, copy)
    client.post(f"/api/claims/{copy}/steps", json={"kind": "message", "content": "Hm"})
    paths = [
        path.format(
            claim_id=copy,
            policy_id=client.get(f"/api/claims/{copy}").json()["policy_id"],
            customer_id=client.get(f"/api/claims/{copy}").json()["customer_id"],
            document="manual",
            number=9,
            run_id=evaluation["run_id"],
            version=2,
        )
        for path, operations in client.get("/openapi.json").json()["paths"].items()
        if "get" in operations and not re.search("evaluations|round|proposal", path)
    ]
    create_dispatch(client)
    add_version()
    add_recipe("1. Read.")
    before = {path: client.get(path) for path in paths}
    assert all(response.status_code == 200 for response in before.values())
    with engine().begin() as db:
        db.execute(update(labels).values(decision="decline", payout=12345.67))
    after = {path: client.get(path).text for path in paths}
    assert after == {path: response.text for path, response in before.items()}
    assert not any("12345.67" in text for text in after.values())
    assert "12345.67" in json.dumps(get(client, evaluation["run_id"]))
