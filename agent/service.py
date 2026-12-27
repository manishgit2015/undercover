"""The agent's service, which starts dispatches and evaluations, and pays a claim
once a handler has signed it off: uv run -m uvicorn agent.service:app --port 8002"""

import logging
import os
import time
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent.checkpoints import checkpointer
from agent.dispatcher import dispatch, evaluate
from agent.lock import AlreadyRunningError, take
from agent.main import get_claim, print_any_character, work_claim
from agent.tools import call_backend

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
ALREADY_RUNNING = "The agent is already running. Wait for it to finish."


class DispatchRequest(BaseModel):
    agents: int = Field(ge=1, le=25, description="The most claim agents at once")


class EvaluationRequest(DispatchRequest):
    claim_set: Literal["evaluation", "held_out"]
    tiny: bool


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


def run_alone(work: Callable[..., object], *args: object) -> None:
    """Start a run in the background, or refuse while another is going."""
    try:
        lock = take()
    except AlreadyRunningError as error:
        raise HTTPException(409, ALREADY_RUNNING) from error

    def locked() -> None:
        with lock:
            if not logged(work, *args):
                logged(stop_runs)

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
    run_alone(dispatch, request.agents, resuming)
    return {"agents": request.agents}


@app.post("/evaluations", status_code=202, operation_id="run_evaluation")
def run_evaluation(request: EvaluationRequest) -> EvaluationRequest:
    """Work copies of a labelled set of claims, or its tiny five, in the background."""
    run_alone(evaluate, request.agents, request.claim_set, request.tiny)
    return request
