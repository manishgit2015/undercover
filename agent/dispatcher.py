"""The dispatcher, which works a run's claims with up to N claim agents at once.

START -> list_claims -> work_claim, once for each claim -> END. There's no model in
it, and it saves nothing: each claim saves its own progress on its own thread.
"""

import logging
from collections.abc import Callable, Set
from contextvars import Context
from typing import Any, TypedDict, cast

from langgraph.errors import NodeError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy, Send

from agent.main import (
    BUSY,
    Run,
    leave,
    model_name,
    reasoning_effort,
    work,
)
from agent.tools import call_backend

logger = logging.getLogger(__name__)
# A claim that hits a rate limit or a timeout is tried this many times in all. It
# waits this many seconds before the second try, then twice as long each time.
TRIES = 4
FIRST_WAIT = 10.0


class Dispatch(TypedDict):
    """What the dispatcher keeps for one run."""

    claims: list[str]


class OneClaim(TypedDict):
    """What each claim agent is sent."""

    claim_id: str


def dispatcher(run: Run, choose: Callable[[], list[str]]) -> CompiledStateGraph:
    """Build the graph that works the claims chosen for a run."""

    def list_claims(state: Dispatch) -> Dispatch:
        """The claims to work in this run."""
        return {"claims": choose()}

    def fan_out(state: Dispatch) -> list[Send]:
        """Send each claim to a claim agent."""
        return [Send("work_claim", {"claim_id": c}) for c in state["claims"]]

    def work_claim(state: OneClaim) -> None:
        """Work one claim, in a context of its own. Otherwise its graph would run as
        a part of this one, and its trace would lose its session."""
        Context().run(work, state["claim_id"], run)

    def give_up(state: OneClaim, error: NodeError) -> None:
        """Leave a claim that can't be finished now, so the run goes on."""
        leave(state["claim_id"], run, error.error)

    builder = StateGraph(Dispatch)
    builder.add_node("list_claims", list_claims)
    builder.add_node(
        "work_claim",
        work_claim,
        retry_policy=RetryPolicy(
            initial_interval=FIRST_WAIT, max_attempts=TRIES, retry_on=BUSY
        ),
        error_handler=cast(Any, give_up),  # its type leaves out the error it's given
    )
    builder.add_edge(START, "list_claims")
    builder.add_conditional_edges("list_claims", fan_out, ["work_claim"])
    builder.add_edge("work_claim", END)
    return builder.compile()


def to_work(run: Run, resuming: Set[str]) -> list[str]:
    """The claims a dispatch works, which the backend keeps with it: those in
    progress or due a payment, and those waiting, oldest submitted first. It leaves
    out the ones the service is paying after a sign-off."""
    queue = call_backend("GET", "/api/claims")
    waiting = [claim for claim in queue if claim["status"] == "waiting"]
    found = waiting + call_backend("GET", "/api/unfinished-claims")
    found.sort(key=lambda claim: (claim["submitted_on"], claim["claim_id"]))
    chosen = [c["claim_id"] for c in found if c["claim_id"] not in resuming]
    call_backend("POST", f"/api/runs/{run.run_id}/claims", {"claim_ids": chosen})
    return chosen


def settings(agents: int) -> dict[str, Any]:
    """What a run is recorded with."""
    effort = reasoning_effort() or "none"
    return {"agents": agents, "model": model_name(), "reasoning_effort": effort}


def dispatch(agents: int, resuming: Set[str] = frozenset()) -> None:
    """Work the queue with up to this many claim agents at once."""
    created = call_backend("POST", "/api/dispatches", settings(agents))
    run = Run(created["run_id"], "dispatch")
    swarm(run, agents, lambda: to_work(run, resuming))


def evaluate(agents: int, claim_set: str, tiny: bool) -> None:
    """Work an evaluation's own copies of a set of claims, as a dispatch would."""
    body = settings(agents) | {"claim_set": claim_set, "tiny": tiny}
    created = call_backend("POST", "/api/evaluations", body)
    run = Run(created["run_id"], "evaluation")
    swarm(run, agents, lambda: created["claim_ids"])


def swarm(run: Run, agents: int, choose: Callable[[], list[str]]) -> None:
    """Work a run's claims, then finish the run."""
    graph = dispatcher(run, choose)
    graph.invoke({"claims": []}, {"max_concurrency": agents})
    call_backend("POST", f"/api/runs/{run.run_id}/finish")
    logger.info("%s finished", run.tag())
