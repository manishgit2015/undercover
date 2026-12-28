"""Plays out the improver's rounds through the API, as its service does, on eight
labelled claims of the tests' own."""

from typing import Any

import pytest
from sqlalchemy import delete, insert, select, update

from backend.database import engine, platform_settings
from backend.evaluations import labels
from backend.tests.test_runs import finish, spend
from backend.tests.test_workflow import decide, start

SIZE = 4
SETS = ("evaluation", "held_out", "held_out")
CHANGE = {
    "instructions": "Decide this travel claim as our handlers do.",
    "model": "openai/gpt-6-luna",
    "reasoning_effort": "low",
    "reason": "Shorter instructions",
}


@pytest.fixture
def few():
    """Label four claims in each set, all to approve for $100."""
    with engine().begin() as db:
        query = select(labels.c.claim_id, labels.c.claim_set)
        ids: dict[str, list[str]] = {"evaluation": [], "held_out": []}
        for claim_id, claim_set in db.execute(query.order_by(labels.c.claim_id)):
            ids[claim_set].append(claim_id)
        db.execute(delete(labels))
        db.execute(
            insert(labels),
            [
                {
                    "claim_id": claim_id,
                    "claim_set": claim_set,
                    "decision": "approve",
                    "payout": 100.0,
                    "reason": f"The handler's reason on {claim_id}",
                    "reference": "Section 3",
                    "tiny": False,
                }
                for claim_set, found in ids.items()
                for claim_id in found[:SIZE]
            ],
        )
    return {claim_set: found[:SIZE] for claim_set, found in ids.items()}


def limit(dollars: float) -> None:
    """Set the spending limit of the settings that rounds have."""
    with engine().begin() as db:
        db.execute(update(platform_settings).values(spending_limit=dollars))


def post(
    client, path: str, body: Any = None, status: int = 200, method: str = "POST"
) -> Any:
    """Send a request, check how it went, and return what came back."""
    response = client.request(method, f"/api{path}", json=body)
    assert response.status_code == status, response.text
    return response.json()


def begin(client, handler_id="HND-01", status=200):
    body = {"handler_id": handler_id, "thread_id": "round-thread"}
    return post(client, "/rounds", body, status)


def get_round(client, round_id):
    return client.get(f"/api/rounds/{round_id}").json()


def plan(client, round_id):
    """Ask which evaluations come next."""
    return post(client, f"/rounds/{round_id}/begin-evaluations")


def create(client, round_id, claim_set="held_out", status=200):
    body = {"claim_set": claim_set}
    return post(client, f"/rounds/{round_id}/evaluations", body, status)


def work(client, evaluation, right=3, cost=0.001, seconds=10):
    """Decide an evaluation's claims, with the first few right, and finish it."""
    run_id = evaluation["run_id"]
    for number, claim_id in enumerate(sorted(evaluation["claim_ids"])):
        assert start(client, claim_id).status_code == 200
        spend(client, claim_id, run_id, seconds, cost)
        answer = ("approve", 100.0) if number < right else ("decline", 0)
        assert decide(client, claim_id, *answer).status_code == 200
    return finish(client, run_id).json()


def evaluate(client, round_id, **played):
    """Run the evaluations a round needs next, then ask what they showed."""
    for claim_set in plan(client, round_id)["claim_sets"]:
        work(client, create(client, round_id, claim_set), **played)
    return post(client, f"/rounds/{round_id}/scores")


def improving(client, **played):
    """A round whose first evaluations are done, so the improver is working."""
    round_id = begin(client)["round_id"]
    evaluate(client, round_id, **played)
    assert get_round(client, round_id)["stage"] == "improving"
    return round_id


def propose(client, round_id, status=200, **change):
    path = f"/rounds/{round_id}/change-proposals"
    return post(client, path, CHANGE | change, status)


def propose_recipe(client, round_id, status=200, recipe="1. Read.", reason="Shorter"):
    path = f"/rounds/{round_id}/recipe-proposals"
    return post(client, path, {"recipe": recipe, "reason": reason}, status)


def approve(client, proposal, handler_id="HND-01", status=200):
    body = {"approved": True, "reason": None, "handler_id": handler_id}
    return post(client, f"/proposals/{proposal['proposal_id']}/decision", body, status)


def reject(client, proposal, reason="Too long", status=200):
    body = {"approved": False, "reason": reason, "handler_id": "HND-01"}
    return post(client, f"/proposals/{proposal['proposal_id']}/decision", body, status)


def trying(client, **change):
    """A round with an approved version to evaluate."""
    round_id = improving(client)
    approve(client, propose(client, round_id, **change))
    return round_id


def end(client, round_id):
    return post(client, f"/rounds/{round_id}/finish")


def versions(client):
    """Whether each version is kept, oldest first."""
    found = client.get("/api/configurations").json()
    return {v["version"]: v["kept"] for v in sorted(found, key=lambda v: v["version"])}


def current(client):
    return client.get("/api/configurations/current").json()["version"]
