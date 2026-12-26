"""The agent's service, which pays a claim once a handler has signed it off:
uv run -m uvicorn agent.service:app --port 8002"""

import logging
import time
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from agent.checkpoints import checkpointer
from agent.main import finish, unfinished
from agent.tools import call_backend

logger = logging.getLogger(__name__)
# Claims are taken one at a time, in the order they're signed off.
worker = ThreadPoolExecutor(max_workers=1)
# The service and the backend start together, so wait this long for it.
BACKEND_TRIES = 30
RETRY_SECONDS = 1.0


def resume(claim_id: str) -> None:
    """Carry on with a claim that's signed off and unpaid, and leave any other
    alone, so a stray call can't start work or pay a held claim."""
    claim = call_backend("GET", f"/api/claims/{claim_id}")
    if claim["sign_off"] and not claim["payment"]:
        print(finish(claim), flush=True)


def pick_up() -> None:
    """Carry on with the claims signed off while the service was away. Connect to
    where progress is saved first, so the next sign-off doesn't wait for that. The
    backend makes the schema it's in, so that waits for the backend."""
    for _ in range(BACKEND_TRIES):
        try:
            claims = unfinished()
            break
        except httpx.TransportError:
            time.sleep(RETRY_SECONDS)
    else:
        logger.warning("The backend can't be reached, so no claims were picked up")
        return
    submit(checkpointer)
    for claim in claims:
        if claim["sign_off"]:
            submit(resume, claim["claim_id"])


def submit(work: Callable[..., object], *args: str) -> None:
    """Queue work, and log what goes wrong. The claim stays as it is, and the
    next run or the service's next start carries on with it."""

    def logged() -> None:
        try:
            work(*args)
        except Exception:
            logger.exception("%s failed", " ".join([work.__name__, *args]))

    worker.submit(logged)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Pick up what was signed off while the service was away."""
    submit(pick_up)
    yield


app = FastAPI(title="UnderCover Agent", lifespan=lifespan)


@app.get("/health", operation_id="agent_health")
def health() -> dict[str, str]:
    """Check that the agent's service is running."""
    return {"status": "ok"}


@app.post("/claims/{claim_id}/resume", status_code=202, operation_id="resume_claim")
def resume_claim(claim_id: str) -> dict[str, str]:
    """Carry on with a claim that a handler has signed off, in the background."""
    submit(resume, claim_id)
    return {"claim_id": claim_id}
