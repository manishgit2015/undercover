"""The claim agent, as a graph that saves its progress after every step.

START -> agent -> tools -> agent, until the decision is recorded. Then an
approval is paid, after a handler's sign-off when the backend asks for one.
"""

import json
import logging
import time
from typing import Annotated, Any, TypedDict

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt

from agent.tools import (
    BackendError,
    call_backend,
    read_heading,
    refused,
    tools_for,
)

logger = logging.getLogger(__name__)

# A claim whose agent calls the model more often than this fails (FR-AGT-12).
MODEL_CALL_LIMIT = 30
# A failed model call is tried again this many times, waiting RETRY_DELAY
# seconds at first.
MODEL_RETRIES = 2
RETRY_DELAY = 1.0


class TooManyModelCalls(Exception):
    """The claim agent was stopped before it reached a decision."""


class ClaimState(TypedDict):
    """What the graph keeps for one claim."""

    messages: Annotated[list[AnyMessage], add_messages]
    model_calls: int
    # From the backend's record of the claim, once the decision is on it.
    decision: str
    payout: float
    status: str


def clock() -> float:
    """The time in seconds, for working out how long work takes."""
    return time.monotonic()


def spent(reply: AIMessage) -> dict[str, Any]:
    """A model call's tokens, and its cost as OpenRouter reports it."""
    tokens = reply.usage_metadata or {"input_tokens": 0, "output_tokens": 0}
    return {
        "input_tokens": tokens["input_tokens"],
        "output_tokens": tokens["output_tokens"],
        "cost": (reply.response_metadata.get("token_usage") or {}).get("cost"),
    }


class Work:
    """One piece of work on a claim, from picking it up to putting it down. The
    backend keeps its cost and time, with the run it was part of."""

    def __init__(self, claim_id: str, run_id: int | None) -> None:
        self.started = clock()
        work = call_backend("POST", f"/api/claims/{claim_id}/work", {"run_id": run_id})
        self.path = f"/api/work/{work['work_id']}"

    def seconds(self) -> float:
        """How long the work has taken so far."""
        return clock() - self.started

    def record(self, reply: AIMessage) -> None:
        """Record a model call, and how long the work has taken."""
        body = spent(reply) | {"seconds": self.seconds()}
        call_backend("POST", f"{self.path}/model-calls", body)

    def finish(self) -> None:
        """Record how long the work took. If that fails, only the time since the last
        model call is lost, so it must not fail the claim, or hide a rate limit."""
        try:
            call_backend("POST", f"{self.path}/finish", {"seconds": self.seconds()})
        except (BackendError, httpx.HTTPError):
            logger.exception("The time wasn't recorded for %s", self.path)


def first_state(claim_id: str) -> ClaimState:
    """Where the work on a claim starts."""
    return {
        "messages": [HumanMessage(f"Claim {claim_id}")],
        "model_calls": 0,
        "decision": "",
        "payout": 0.0,
        "status": "in_progress",
    }


def steps(message: AnyMessage) -> list[tuple[str, str]]:
    """Turn one message from the agent's work into steps for the dashboard."""
    if isinstance(message, ToolMessage):
        if message.name == "read_section" and read_heading(message.text):
            return [("read", message.text)]
        return [("tool_result", f"{message.name}: {message.text}")]
    found = []
    if message.text:
        found.append(("message", message.text))
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            args = ", ".join(f"{k}={json.dumps(v)}" for k, v in call["args"].items())
            found.append(("tool_call", f"{call['name']}({args})"))
    return found


def record(claim_id: str, found: list[tuple[str, str]]) -> None:
    """Record steps on the claim for the dashboard."""
    for kind, content in found:
        body = {"kind": kind, "content": content}
        call_backend("POST", f"/api/claims/{claim_id}/steps", body)


def recorded_decision(messages: list[ToolMessage]) -> dict[str, Any]:
    """The decision, the payout and the claim's status, from the backend's reply
    to record_decision, or nothing when no decision has been recorded."""
    for message in messages:
        if message.name == "record_decision" and not refused(message.text):
            claim = json.loads(message.text)
            decision = claim["decision"]
            return {
                "decision": decision["decision"],
                "payout": decision["payout"],
                "status": claim["status"],
            }
    return {}


def after_agent(state: ClaimState) -> str:
    """Run the tools the model asked for, or end without a decision."""
    last = state["messages"][-1]
    return "tools" if isinstance(last, AIMessage) and last.tool_calls else END


def after_tools(state: ClaimState) -> str:
    """Carry on until there's a decision. Then pay an approval, or wait when the
    backend holds it for a sign-off."""
    if not state["decision"]:
        return "agent"
    if state["decision"] != "approve":
        return END
    return "sign_off" if state["status"] == "waiting_for_sign_off" else "pay"


def claim_graph(
    claim_id: str,
    work: Work,
    llm: BaseChatModel,
    instructions: str,
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    """Build the graph for one claim. Each node records its steps before it
    finishes, so a step can be recorded twice after a stop, but never lost."""
    tools = tools_for(claim_id)
    toolbox = ToolNode(tools)
    model_with_tools = llm.bind_tools(tools).with_retry(
        stop_after_attempt=MODEL_RETRIES + 1,
        exponential_jitter_params={"initial": RETRY_DELAY, "jitter": RETRY_DELAY},
    )
    system_message = SystemMessage(instructions)

    def agent(state: ClaimState) -> dict[str, Any]:
        """Call the model with the conversation so far."""
        if state["model_calls"] >= MODEL_CALL_LIMIT:
            raise TooManyModelCalls(f"No decision after {MODEL_CALL_LIMIT} model calls")
        reply = model_with_tools.invoke([system_message, *state["messages"]])
        work.record(reply)
        record(claim_id, steps(reply))
        return {"messages": [reply], "model_calls": state["model_calls"] + 1}

    def use_tools(state: ClaimState) -> dict[str, Any]:
        """Run the tools the model asked for, and note a recorded decision."""
        results = toolbox.invoke({"messages": state["messages"]})["messages"]
        for result in results:
            record(claim_id, steps(result))
        return {"messages": results, **recorded_decision(results)}

    def sign_off(state: ClaimState) -> dict[str, Any]:
        """Wait for a handler to sign off a payout the backend holds."""
        interrupt({"claim_id": claim_id, "payout": state["payout"]})
        return {}

    def pay(state: ClaimState) -> dict[str, Any]:
        """Pay the approved payout. The backend pays a claim once, however often
        it's asked, and refuses a claim that still needs a sign-off."""
        amount = {"amount": state["payout"]}
        claim = call_backend("POST", f"/api/claims/{claim_id}/payment", amount)
        record(claim_id, [("message", f"Paid ${state['payout']:,.2f}.")])
        return {"status": claim["status"]}

    builder = StateGraph(ClaimState)
    builder.add_node("agent", agent)
    builder.add_node("tools", use_tools)
    builder.add_node("sign_off", sign_off)
    builder.add_node("pay", pay)

    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", after_agent, ["tools", END])
    builder.add_conditional_edges(
        "tools", after_tools, ["agent", "sign_off", "pay", END]
    )
    builder.add_edge("sign_off", "pay")
    builder.add_edge("pay", END)
    return builder.compile(checkpointer=checkpointer)
