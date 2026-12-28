"""The agent's tools, each named after the backend operation it calls."""

import re
from typing import Any, Literal

import httpx
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

# Not localhost: Windows tries IPv6 first and waits 2 seconds on every connection.
BACKEND_URL = "http://127.0.0.1:8000"
REFUSED = "Refused with status "
# The model writes the ids in some paths. An id with dots in it, such as
# "../evaluations/1", would lead to another operation: that one gives the handlers'
# decisions. So a path is only letters, digits, "-" and "_", between slashes.
PLAIN_PATH = re.compile(r"(/[A-Za-z0-9_-]+)+")
DOCUMENT_NAMES = {"wording": "Wording", "manual": "Manual"}


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def request(
    method: str, path: str, body: dict[str, Any] | None = None
) -> httpx.Response:
    """Send one request to the backend, unless its path could lead elsewhere."""
    if not PLAIN_PATH.fullmatch(path):
        return httpx.Response(422, json={"detail": "That isn't a valid id"})
    with backend() as client:
        return client.request(method, path, json=body)


def reply(response: httpx.Response) -> str:
    """Give the model the backend's answer, or its reason for refusing."""
    if response.is_success:
        return response.text
    return f"{REFUSED}{response.status_code}: {response.text}"


def refused(text: str) -> bool:
    """Whether a tool result is the backend's refusal."""
    return text.startswith(REFUSED)


class BackendError(Exception):
    """The backend refused a request the agent's work depends on."""

    def __init__(self, reason: str, status: int | None = None) -> None:
        super().__init__(f"{status}: {reason}" if status else reason)
        self.reason = reason
        self.status = status


def reason(response: httpx.Response) -> str:
    """Why the backend refused, or what it sent when it failed."""
    try:
        return response.json()["detail"]
    except ValueError:
        return response.text


def call_backend(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Call the backend and return its JSON, raising if it refuses."""
    response = request(method, path, body)
    if response.is_error:
        raise BackendError(reason(response), response.status_code)
    return response.json()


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


class CoveredLine(BaseModel):
    """One covered item or expense on the claim."""

    description: str = Field(min_length=1, description="What the item or expense is")
    amount: float = Field(
        ge=0,
        description="The total claimed for the line in US dollars, before any limits."
        " For several items, the total for all of them",
    )
    kind: Literal[
        "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
    ] = Field(
        description="item: a belonging, or a pair or set that counts as one item."
        " electronics: only a phone, tablet, laptop, camera or its lens, e-reader or"
        " smartwatch; any other device is an item. cash: cash that was lost or stolen."
        " expense: any other cost with a receipt, such as a medical bill, a meal, a"
        " taxi, a fee or a prepaid trip cost. hotel: a hotel during a trip delay."
        " meals_without_receipts: meals during a trip delay with no receipts."
    )
    quantity: int = Field(
        default=1,
        ge=1,
        description="How many separate items the line holds, such as 3 for three"
        " shirts. A pair or a set is one item",
    )
    nights: int = Field(default=0, ge=0, description="For a hotel, the nights")
    hours: float = Field(
        default=0,
        ge=0,
        description="For meals without receipts, the length of the delay in hours",
    )


def read_heading(text: str) -> bool:
    """Whether a tool result is a section the agent read."""
    return text.startswith(
        tuple(f"{name} section " for name in DOCUMENT_NAMES.values())
    )


def tools_for(claim_id: str) -> list[BaseTool]:
    """The agent's tools for one claim. The claim's own tools are bound to its
    id, so the model can't read or decide any other claim. Paying isn't a tool:
    the graph pays."""

    @tool
    def get_claim() -> str:
        """Get one claim in full: the story, the items claimed and the documents."""
        return reply(request("GET", f"/api/claims/{claim_id}"))

    @tool(parse_docstring=True)
    def calculate_payout(
        benefit: Literal[
            "trip_cancellation",
            "trip_interruption",
            "trip_delay",
            "baggage_delay",
            "baggage",
            "passport",
            "emergency_medical",
        ],
        lines: list[CoveredLine],
        paid_by_others: float = 0,
    ) -> str:
        """Work out the payout on an approved claim with UnderCover's payout rules.

        Args:
            benefit: The benefit the claim is paid under
            lines: The covered items and expenses, one for each line of the claim,
                with any excluded ones left out. A pair or a set counts as one item
            paid_by_others: Anything a carrier, hotel or other party has paid or
                refunded for the same loss, in US dollars
        """
        body = {
            "benefit": benefit,
            "lines": [line.model_dump() for line in lines],
            "paid_by_others": paid_by_others,
        }
        return reply(request("POST", f"/api/claims/{claim_id}/payout", body))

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

    return [
        get_claim,
        get_policy,
        get_claim_history,
        list_sections,
        read_section,
        calculate_payout,
        record_decision,
    ]
