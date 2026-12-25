"""The UnderCover Agent."""

import json
import os
import uuid
from typing import Any, NamedTuple

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import SecretStr

from agent import tracing
from agent.tools import queue_tools, read_heading, request, tools_for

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
# The queue agent may call the model 20 times, and 5 more for each place
# under the run's cap (D-14). It's reminded of missed claims at most twice.
QUEUE_CALLS = 20
CALLS_PER_PLACE = 5
REMINDERS = 2
NOTHING_WAITING = "No claims are waiting."
NO_SUMMARY = "The queue agent finished without a summary."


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
    """Stop an agent after this many model calls on its thread, and retry a
    failed call."""
    return [
        ModelCallLimitMiddleware(thread_limit=calls, exit_behavior="error"),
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
        config=tracing.claim_config(claim_id, thread_id),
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


class Report(NamedTuple):
    """What became of one claim: its line, and whether it was started."""

    line: str
    started: bool


def attempt(claim_id: str, llm: BaseChatModel | None = None) -> Report:
    """Work one claim with a fresh claim agent, and report what became of it.
    A claim that fails before it's decided goes back in the queue, or is left
    for a handler when it has failed before. The line comes from the backend's
    record, never from the agent's own words."""
    problem = NO_DECISION
    try:
        run(claim_id, str(uuid.uuid4()), llm)
    except NotStarted as error:
        return Report(f"{claim_id}  not started: {error}", started=False)
    except Exception as error:  # any failure before a decision is counted
        problem = describe(error)
    report = settle(claim_id, problem)
    tracing.send()
    return report


def settle(claim_id: str, problem: str) -> Report:
    """Finish a claim once its agent has ended: fail it if it's undecided, or
    pay an approval that wasn't paid."""
    claim = call_backend("GET", f"/api/claims/{claim_id}")
    if claim["status"] == "in_progress":
        return Report(fail(claim_id, problem), started=True)
    decision = claim["decision"]
    unpaid = claim["status"] == "decided" and claim["payment"] is None
    if decision["decision"] == "approve" and unpaid:
        payment = {"amount": decision["payout"]}
        call_backend("POST", f"/api/claims/{claim_id}/payment", payment)
        claim = call_backend("GET", f"/api/claims/{claim_id}")
    return Report(outcome(claim), started=True)


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim with a fresh claim agent, and report it in one line."""
    return attempt(claim_id, llm).line


class Queue:
    """One run of the queue: its cap, and the claims it has started."""

    def __init__(self, cap: int, llm: BaseChatModel | None) -> None:
        self.cap = cap
        self.llm = llm
        self.started: list[str] = []

    def work(self, claim_id: str) -> str:
        """Work a claim, unless it would take a place beyond the cap. A retry
        of a claim this run started doesn't take a new place (D-03)."""
        if claim_id not in self.started and len(self.started) >= self.cap:
            return (
                f"{claim_id}  not started: The run's cap of {self.cap} claims"
                " is reached"
            )
        report = attempt(claim_id, self.llm)
        if report.started and claim_id not in self.started:
            self.started.append(claim_id)
        print(report.line, flush=True)
        return report.line

    def missed(self) -> list[str]:
        """The waiting claims the run should still work: those it started that
        are back in the queue, and enough new ones to fill its places (D-08)."""
        claims = call_backend("GET", "/api/claims")
        waiting = [c["claim_id"] for c in claims if c["status"] == "waiting"]
        places = self.cap - len(self.started)
        new = [c for c in waiting if c not in self.started][: max(places, 0)]
        return sorted([c for c in waiting if c in self.started] + new)


def work_queue(
    cap: int | None = None,
    llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
) -> str:
    """Run the queue: a queue agent hands each waiting claim to a fresh claim
    agent, up to the cap, and keeps its to-do list. Print each claim's line as
    it's worked, then the run's summary, and return the summary."""
    claims = call_backend("GET", "/api/claims")
    open_claims = [c for c in claims if c["status"] in ("waiting", "in_progress")]
    if not open_claims:
        print(NOTHING_WAITING)
        return NOTHING_WAITING
    cap = cap or len(open_claims)
    run_id = call_backend("POST", "/api/runs", {"cap": cap, "model": model_name()})[
        "run_id"
    ]
    queue = Queue(cap, claim_llm)

    @tool("work_claim")
    def hand_out(claim_id: str) -> str:
        """Work one claim with a fresh claim agent, and get back a one-line
        report of what became of it."""
        return queue.work(claim_id)

    agent = create_agent(
        llm or model(),
        tools=[*queue_tools(run_id), hand_out],
        system_prompt=call_backend("GET", "/api/instructions")["queue"],
        middleware=limits(QUEUE_CALLS + CALLS_PER_PLACE * cap),
        checkpointer=InMemorySaver(),
    )
    config: RunnableConfig = {"configurable": {"thread_id": f"run-{run_id}"}}
    message = f"Run {run_id}. Work the waiting claims, at most {cap} new claims."
    try:
        summary, missed = NO_SUMMARY, []
        for reminder in range(REMINDERS + 1):
            if reminder:
                message = (
                    "These claims are still waiting and this run should work them:"
                    f" {', '.join(missed)}. Work them before you finish."
                )
            state = agent.invoke(
                {"messages": [{"role": "user", "content": message}]}, config
            )
            summary = state["messages"][-1].text or NO_SUMMARY
            missed = queue.missed()
            if not missed:
                break
        if missed:
            summary += (
                f"\n\nMissed: {', '.join(missed)} still waiting when the run finished."
            )
    except Exception as error:  # the run finishes, with the reason it stopped
        summary = f"The run stopped: {describe(error)}"
    call_backend("POST", f"/api/runs/{run_id}/finish", {"summary": summary})
    print(summary)
    return summary
