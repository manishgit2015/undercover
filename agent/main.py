"""The UnderCover Agent."""

import json
import os
import uuid
from collections import Counter
from typing import Any

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import SecretStr

from agent.tools import read_heading, request, tools_for

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
# A run that calls the model more often than this is stopped (FR-AGT-12).
MODEL_CALL_LIMIT = 25
# Each model call times out after this many seconds, and a failed call is
# tried again this many times, waiting RETRY_DELAY seconds at first.
MODEL_TIMEOUT = 120
MODEL_RETRIES = 2
RETRY_DELAY = 1.0
NO_DECISION = "The agent ended without a decision"


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=MODEL_TIMEOUT,
        max_retries=0,
    )


def model_name() -> str:
    """The name of the model the agent uses."""
    return os.getenv("MODEL_NAME") or DEFAULT_MODEL


class BackendError(Exception):
    """The backend refused a request the agent's run depends on."""


class NotStarted(BackendError):
    """The backend refused to start a claim, so nothing was done to it."""


def call_backend(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Call the backend and return its JSON, raising if it refuses."""
    response = request(method, path, body)
    if response.is_error:
        raise BackendError(f"{response.status_code}: {response.json()['detail']}")
    return response.json()


def limits(calls: int) -> list[AgentMiddleware[Any, Any]]:
    """Stop an agent after this many model calls, and retry a failed call."""
    return [
        ModelCallLimitMiddleware(run_limit=calls, exit_behavior="error"),
        ModelRetryMiddleware(
            max_retries=MODEL_RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
        ),
    ]


def steps(message: AnyMessage) -> list[tuple[str, str]]:
    """Turn one message from the agent's run into steps for the dashboard."""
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


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, recording each step with the backend, and return the reply."""
    try:
        call_backend("POST", f"/api/claims/{claim_id}/start", {"thread_id": thread_id})
    except BackendError as error:
        raise NotStarted(str(error)) from error
    instructions = call_backend("GET", "/api/instructions")["claim"]
    agent = create_agent(
        llm or model(),
        tools=tools_for(claim_id),
        system_prompt=instructions,
        middleware=limits(MODEL_CALL_LIMIT),
        checkpointer=InMemorySaver(),
    )
    states = agent.stream(
        {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="values",
    )
    messages = next(states)["messages"]
    for state in states:
        for message in state["messages"][len(messages) :]:
            for kind, content in steps(message):
                call_backend(
                    "POST",
                    f"/api/claims/{claim_id}/steps",
                    {"kind": kind, "content": content},
                )
        messages = state["messages"]
    return messages[-1].text


def describe(error: Exception) -> str:
    """A short reason for a failure, for the claim's record and the report."""
    lines = str(error).splitlines()
    return f"{type(error).__name__}: {lines[0] if lines else 'no detail'}"[:300]


def fail(claim_id: str, reason: str) -> str:
    """Count a failure on a claim, and report where it went."""
    claim = call_backend("POST", f"/api/claims/{claim_id}/fail", {"reason": reason})
    if claim["status"] == "left_for_handler":
        return f"{claim_id}  failed twice, left for a handler: {reason}"
    return f"{claim_id}  failed once, back in the queue: {reason}"


def outcome(claim: dict[str, Any]) -> str:
    """Report a decided claim in one line: its decision, payout and payment."""
    decision = claim["decision"]
    line = f"{claim['claim_id']}  {decision['decision']}  ${decision['payout']:,.2f}"
    if claim["status"] == "waiting_for_sign_off":
        return f"{line}  waiting for sign-off"
    if claim["payment"] is not None:
        return f"{line}  paid"
    return line


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim with a fresh claim agent, and report it in one line.
    A claim that fails before it's decided goes back in the queue, or is left
    for a handler when it has failed before. The line comes from the backend's
    record, never from the agent's own words."""
    problem = NO_DECISION
    try:
        run(claim_id, str(uuid.uuid4()), llm)
    except NotStarted as error:
        return f"{claim_id}  not started: {error}"
    except Exception as error:  # any failure before a decision is counted
        problem = describe(error)
    claim = call_backend("GET", f"/api/claims/{claim_id}")
    if claim["status"] == "in_progress":
        return fail(claim_id, problem)
    decision = claim["decision"]
    unpaid = claim["status"] == "decided" and claim["payment"] is None
    if decision["decision"] == "approve" and unpaid:
        payment = {"amount": decision["payout"]}
        call_backend("POST", f"/api/claims/{claim_id}/payment", payment)
        claim = call_backend("GET", f"/api/claims/{claim_id}")
    return outcome(claim)


def work_queue() -> None:
    """Work every waiting claim in queue order, printing each decision and a count."""
    outcomes: Counter[str] = Counter()
    for claim in call_backend("GET", "/api/claims"):
        if claim["status"] != "waiting":
            continue
        claim_id = claim["claim_id"]
        try:
            run(claim_id, str(uuid.uuid4()))
        except Exception as error:  # one failed claim shouldn't stop the queue
            print(f"{claim_id}  failed: {error}", flush=True)
            outcomes["failed"] += 1
            continue
        decision = call_backend("GET", f"/api/claims/{claim_id}")["decision"]
        if decision is None:
            print(f"{claim_id}  undecided", flush=True)
            outcomes["undecided"] += 1
        else:
            outcome = decision["decision"]
            print(f"{claim_id}  {outcome}  ${decision['payout']:,.2f}", flush=True)
            outcomes[outcome] += 1
    counts = ", ".join(f"{outcomes[name]} {name}" for name in sorted(outcomes))
    print(f"Worked {outcomes.total()} claims: {counts or 'none waiting'}")
