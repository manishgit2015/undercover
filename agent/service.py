"""The agent's service, which starts dispatches and evaluations, works the improver's
rounds, and pays a claim once a handler has signed it off:
uv run -m uvicorn agent.service:app --port 8002"""

import logging
import os
import socket
import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import improver
from agent import improver_client as client
from agent.checkpoints import checkpointer
from agent.dispatcher import dispatch, evaluate
from agent.lock import AlreadyRunningError, take
from agent.main import get_claim, print_any_character, work_claim
from agent.tools import BackendError, call_backend

logger = logging.getLogger(__name__)
# Signed-off claims are paid one at a time, in the order they're signed off. A
# dispatch has a thread of its own, so a sign-off never waits for it.
worker = ThreadPoolExecutor(max_workers=1)
runner = ThreadPoolExecutor(max_workers=1)
# The claims given to the worker, which a dispatch leaves alone.
resuming: set[str] = set()
# The service and the backend start together, so wait this long for it.
BACKEND_TRIES = 30
RETRY_SECONDS = 1.0
# What a refused start says when another process has the lock.
ALREADY_RUNNING = "The agent is already running"
DISPATCH = "A dispatch is running"
EVALUATION = "An evaluation is running"
# What this process is running, for the reason a start is refused.
going = {"what": ALREADY_RUNNING}


class DispatchRequest(BaseModel):
    agents: int = Field(ge=1, le=25, description="The most claim agents at once")


class EvaluationRequest(DispatchRequest):
    claim_set: Literal["evaluation", "held_out"]
    tiny: bool


class RoundRequest(BaseModel):
    handler_id: str


class ProposalDecision(RoundRequest):
    approved: bool
    reason: str | None


def resume(claim_id: str) -> None:
    """Carry on with a claim that's signed off and unpaid, and leave any other
    alone, so a stray call can't start work or pay a held claim."""
    try:
        claim = get_claim(claim_id)
        if claim["sign_off"] and not claim["payment"]:
            print(work_claim(claim_id), flush=True)
    finally:
        resuming.discard(claim_id)


def wait_for_backend() -> bool:
    """Wait for the backend, which starts beside the service."""
    for _ in range(BACKEND_TRIES):
        try:
            call_backend("GET", "/api/health")
        except httpx.TransportError:
            time.sleep(RETRY_SECONDS)
        else:
            return True
    logger.warning("The backend can't be reached, so nothing was picked up")
    return False


def pick_up() -> None:
    """Carry on with the claims signed off while the service was away. Connect to
    where progress is saved first, so the next sign-off doesn't wait for that. The
    backend makes the schema it's in, so that waits for the backend."""
    if not wait_for_backend():
        return
    logged(checkpointer)
    for claim in call_backend("GET", "/api/unfinished-claims"):
        if claim["sign_off"]:
            pay(claim["claim_id"])


def stop_runs() -> None:
    """Mark a run that ended before it finished as stopped."""
    call_backend("POST", "/api/runs/stop")


def stop_old_runs() -> None:
    """Mark a run that ended with the last service as stopped. The runner does this
    before any run it's given."""
    if wait_for_backend():
        stop_runs()


def logged(work: Callable[..., object], *args: object) -> bool:
    """Do work, and log what goes wrong. A claim stays as it is, and the next
    dispatch or the service's next start carries on with it."""
    try:
        work(*args)
    except Exception:
        logger.exception("%s failed", " ".join([work.__name__, *map(str, args)]))
        return False
    return True


def pay(claim_id: str) -> None:
    """Pay a signed-off claim in the background."""
    resuming.add(claim_id)
    worker.submit(logged, resume, claim_id)


@contextmanager
def alone(what: str) -> Iterator[socket.socket]:
    """Take the lock for a run, or refuse with what's running. It's given back if the
    run is refused, and otherwise when the run ends."""
    try:
        lock = take()
    except AlreadyRunningError as error:
        reason = f"{going['what']}. Wait for it to finish."
        raise HTTPException(409, reason) from error
    going["what"] = what
    try:
        yield lock
    except BackendError as error:
        give_back(lock)
        raise HTTPException(error.status or 500, error.reason) from error
    except BaseException:
        give_back(lock)
        raise


def give_back(lock: socket.socket) -> None:
    """Let the next run start."""
    going["what"] = ALREADY_RUNNING
    lock.close()


def in_background(
    lock: socket.socket, work: Callable[..., object], *args: object
) -> None:
    """Do a run's work in the background, then give back the lock."""

    def locked() -> None:
        try:
            if not logged(work, *args):
                logged(stop_runs)
        finally:
            give_back(lock)

    runner.submit(locked)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Pick up what was signed off while the service was away. End at once when
    it's stopped: Python would wait for every model call to return, which can take
    minutes, and each claim carries on from its last saved step anyway."""
    print_any_character()
    runner.submit(logged, stop_old_runs)
    worker.submit(logged, pick_up)
    yield
    os._exit(0)


app = FastAPI(title="UnderCover Agent", lifespan=lifespan)


@app.get("/health", operation_id="agent_health")
def health() -> dict[str, str]:
    """Check that the agent's service is running."""
    return {"status": "ok"}


@app.post("/claims/{claim_id}/resume", status_code=202, operation_id="resume_claim")
def resume_claim(claim_id: str) -> dict[str, str]:
    """Carry on with a claim that a handler has signed off, in the background."""
    pay(claim_id)
    return {"claim_id": claim_id}


@app.post("/dispatches", status_code=202, operation_id="run_dispatch")
def run_dispatch(request: DispatchRequest) -> dict[str, int]:
    """Work the queue with up to N claim agents at once, in the background."""
    with alone(DISPATCH) as lock:
        in_background(lock, dispatch, request.agents, resuming)
    return {"agents": request.agents}


@app.post("/evaluations", status_code=202, operation_id="run_evaluation")
def run_evaluation(request: EvaluationRequest) -> EvaluationRequest:
    """Work copies of a labelled set of claims, or its tiny five, in the background."""
    with alone(EVALUATION) as lock:
        args = (request.agents, request.claim_set, request.tiny)
        in_background(lock, evaluate, *args)
    return request


def working_on(round_id: int) -> str:
    """What a refused start says while the improver works."""
    return f"The improver is working on round {round_id}"


@app.post("/rounds", status_code=202, operation_id="run_round")
def run_round(request: RoundRequest) -> dict[str, int]:
    """Create a round for the improver, and work it in the background."""
    with alone("The improver is starting a round") as lock:
        # The runner does this too, so it comes after the last service's round is
        # stopped.
        create = runner.submit(
            client.create_round, request.handler_id, str(uuid.uuid4())
        )
        found = create.result()
        going["what"] = working_on(found["round_id"])
        in_background(lock, improver.begin, found)
    return {"round_id": found["round_id"]}


@app.post(
    "/proposals/{proposal_id}/decision", status_code=202, operation_id="carry_on_round"
)
def carry_on_round(proposal_id: int, request: ProposalDecision) -> dict[str, int]:
    """Record a handler's decision on a proposal, and carry on with its round."""
    with alone("The improver is starting on a handler's decision") as lock:
        found = client.get_round(client.get_proposal(proposal_id)["round_id"])
        round_id = found["round_id"]
        waiting = found["stage"] in ("change_waiting", "recipe_waiting")
        if waiting and not improver.paused(found):
            client.abandon_round(round_id, improver.LOST)
            raise HTTPException(409, f"Round {round_id} was stopped. {improver.LOST}")
        record = runner.submit(
            client.record_decision, proposal_id, request.model_dump()
        )
        proposal = record.result()
        going["what"] = working_on(round_id)
        in_background(lock, improver.decided, found, proposal)
    return {"round_id": round_id}
