"""The improver's calls to the backend, and its service's. This is the only part of the
agent that reaches the evaluations' scores and the handlers' decisions, and the claim
agent never uses it (SEC-03)."""

from typing import Any

from langchain_core.messages import AIMessage

from agent.graph import spent
from agent.tools import call_backend

Json = dict[str, Any]


def create_round(handler_id: str, thread_id: str) -> Json:
    """Create a round, which one handler has started."""
    body = {"handler_id": handler_id, "thread_id": thread_id}
    return call_backend("POST", "/api/rounds", body)


def get_round(round_id: int) -> Json:
    """A round as it stands."""
    return call_backend("GET", f"/api/rounds/{round_id}")


def get_recipe(version: int) -> str:
    """The text of one version of the recipe."""
    recipes = call_backend("GET", "/api/recipes")
    return next(r["recipe"] for r in recipes if r["version"] == version)


def read_results(round_id: int) -> Json:
    """What the improver works from."""
    return call_backend("GET", f"/api/rounds/{round_id}/results")


def propose(round_id: int, kind: str, proposal: Json) -> Json:
    """Put a change or a recipe to a handler, unless the backend refuses it."""
    path = f"/api/rounds/{round_id}/{kind}-proposals"
    return call_backend("POST", path, proposal)


def get_proposal(proposal_id: int) -> Json:
    """A proposal, with its round."""
    return call_backend("GET", f"/api/proposals/{proposal_id}")


def record_decision(proposal_id: int, decision: Json) -> Json:
    """Record a handler's approval or rejection."""
    path = f"/api/proposals/{proposal_id}/decision"
    return call_backend("POST", path, decision)


def begin_evaluations(round_id: int) -> Json:
    """Which evaluations a round runs next, or why it can't."""
    return call_backend("POST", f"/api/rounds/{round_id}/begin-evaluations")


def create_evaluation(round_id: int, claim_set: str) -> Json:
    """Create one of a round's evaluations."""
    path = f"/api/rounds/{round_id}/evaluations"
    return call_backend("POST", path, {"claim_set": claim_set})


def record_scores(round_id: int) -> Json:
    """What a round's evaluations showed, and the verdict on a new version."""
    return call_backend("POST", f"/api/rounds/{round_id}/scores")


def record_call(round_id: int, reply: AIMessage) -> None:
    """Record one of the improver's model calls, with its cost."""
    call_backend("POST", f"/api/rounds/{round_id}/model-calls", spent(reply))


def finish_round(round_id: int) -> Json:
    """Finish a round once the improver ends."""
    return call_backend("POST", f"/api/rounds/{round_id}/finish")


def abandon_round(round_id: int, reason: str) -> Json:
    """Stop a round that can't go on, unless it has already ended."""
    return call_backend("POST", f"/api/rounds/{round_id}/abandon", {"reason": reason})
