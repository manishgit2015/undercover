"""Every call the backend makes to the agent's service."""

import logging
import os
from http import HTTPStatus

import httpx
from fastapi import HTTPException

logger = logging.getLogger(__name__)

# The agent's service, unless UNDERCOVER_AGENT names another address.
AGENT_URL = "http://127.0.0.1:8002"
AGENT_TIMEOUT = 5
NOT_RUNNING = "The agent's service isn't running, so nothing was started."
NO_ANSWER = "The agent's service didn't answer. Check whether the run has started."


def ask(path: str, body: dict[str, object] | None = None) -> httpx.Response:
    """Ask the agent's service for something, which it does in the background."""
    url = os.getenv("UNDERCOVER_AGENT") or AGENT_URL
    return httpx.post(f"{url}{path}", json=body, timeout=AGENT_TIMEOUT)


def tell_agent(claim_id: str) -> None:
    """Tell the agent that a claim is signed off. If it can't be reached, the
    sign-off stands, and the agent finds the claim when it next starts or runs."""
    try:
        ask(f"/claims/{claim_id}/resume").raise_for_status()
    except httpx.HTTPError as error:
        logger.warning(
            "The agent wasn't told that %s is signed off: %s", claim_id, error
        )


def start(path: str, body: dict[str, object]) -> None:
    """Start a run, or raise a 409 when one is going, or a 503 when the service
    can't be asked."""
    try:
        response = ask(path, body)
        if response.status_code == HTTPStatus.CONFLICT:
            raise HTTPException(409, response.json()["detail"])
        response.raise_for_status()
    except httpx.ConnectError as error:
        raise HTTPException(503, NOT_RUNNING) from error
    except httpx.HTTPError as error:
        logger.warning("The agent's service failed to start a run: %s", error)
        raise HTTPException(503, NO_ANSWER) from error
