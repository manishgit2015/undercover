"""The agent's tools, each named after the backend operation it calls."""

from typing import Any, Literal

import httpx
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

BACKEND_URL = "http://localhost:8000"
DOCUMENT_NAMES = {"wording": "Wording", "manual": "Manual"}


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def request(
    method: str, path: str, body: dict[str, Any] | None = None
) -> httpx.Response:
    """Send one request to the backend."""
    with backend() as client:
        return client.request(method, path, json=body)


def reply(response: httpx.Response) -> str:
    """Give the model the backend's answer, or its reason for refusing."""
    if response.is_success:
        return response.text
    return f"Refused with status {response.status_code}: {response.text}"


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    return reply(request("GET", f"/api/policies/{policy_id}"))


@tool
def get_claim_history(customer_id: str) -> str:
    """Get a customer's earlier claims, with the outcome and the amount paid."""
    return reply(request("GET", f"/api/customers/{customer_id}/claims"))


@tool
def list_sections() -> str:
    """List the sections of the policy wording and the claims manual."""
    return reply(request("GET", "/api/sections"))


@tool
def read_section(document: Literal["wording", "manual"], number: int) -> str:
    """Read one section of the policy wording or the claims manual."""
    response = request("GET", f"/api/sections/{document}/{number}")
    if response.is_error:
        return reply(response)
    section = response.json()
    name = DOCUMENT_NAMES[document]
    return f"{name} section {number}: {section['title']}\n\n{section['text']}"


class TodoItem(BaseModel):
    """One item on the queue agent's to-do list."""

    content: str = Field(min_length=1)
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


@tool
def list_claims() -> str:
    """List every claim in the queue, in id order, with its status."""
    return reply(request("GET", "/api/claims"))


def queue_tools(run_id: int) -> list[BaseTool]:
    """The queue agent's own tools, bound to its run."""

    @tool
    def write_todos(todos: list[TodoItem]) -> str:
        """Replace the run's to-do list with these items, in order. Send every
        item each time."""
        body = {"todos": [todo.model_dump() for todo in todos]}
        response = request("POST", f"/api/runs/{run_id}/todos", body)
        if response.is_error:
            return reply(response)
        return f"The to-do list has {len(todos)} items."

    return [list_claims, write_todos]


def read_heading(text: str) -> bool:
    """Whether a tool result is a section the agent read."""
    return text.startswith(
        tuple(f"{name} section " for name in DOCUMENT_NAMES.values())
    )


def tools_for(claim_id: str) -> list[BaseTool]:
    """The agent's tools for one claim. The claim's own tools are bound to its
    id, so the model can't read, decide or pay any other claim."""

    @tool
    def get_claim() -> str:
        """Get one claim in full: the story, the items claimed and the documents."""
        return reply(request("GET", f"/api/claims/{claim_id}"))

    @tool
    def record_decision(
        decision: Literal["approve", "decline", "refer"],
        payout: float,
        section: str,
        reason: str,
    ) -> str:
        """Record the decision; an approval over the limit waits for sign-off."""
        body = {
            "decision": decision,
            "payout": payout,
            "section": section,
            "reason": reason,
        }
        return reply(request("POST", f"/api/claims/{claim_id}/decision", body))

    @tool
    def pay_claim(amount: float) -> str:
        """Pay an approved claim its payout, unless it needs a handler's sign-off."""
        body = {"amount": amount}
        return reply(request("POST", f"/api/claims/{claim_id}/payment", body))

    return [
        get_claim,
        get_policy,
        get_claim_history,
        list_sections,
        read_section,
        record_decision,
        pay_claim,
    ]
