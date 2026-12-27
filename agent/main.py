"""The UnderCover Agent."""

import logging
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import Context
from typing import Any, NamedTuple

import httpx
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from pydantic import SecretStr

from agent import graph, tracing
from agent.checkpoints import checkpointer
from agent.graph import Work, claim_graph, first_state
from agent.tools import BackendError, call_backend, queue_tools

logger = logging.getLogger(__name__)
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
DEFAULT_EFFORT = "low"
# Each model call times out after this many seconds.
MODEL_TIMEOUT = 120
NO_DECISION = "The agent ended without a decision"
# The queue agent may call the model 20 times, and 5 more for each place
# under the run's cap (D-14). It's reminded of missed claims at most twice.
QUEUE_CALLS = 20
CALLS_PER_PLACE = 5
REMINDERS = 2
SEE_DASHBOARD = "The dashboard shows what was recorded."
NOTHING_WAITING = "No claims are waiting."
CARRIED_ON = "Carried on with the claims left unfinished:"
NO_SUMMARY = "The queue agent finished without a summary."


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    return ChatOpenAI(
        model=model_name(),
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=reasoning_effort(),
        timeout=MODEL_TIMEOUT,
        max_retries=0,
    )


def model_name() -> str:
    """The name of the model the agent uses."""
    return os.getenv("MODEL_NAME") or DEFAULT_MODEL


def reasoning_effort() -> str | None:
    """How hard the model is asked to think: only the default model is told."""
    return None if os.getenv("MODEL_NAME") else DEFAULT_EFFORT


class NotStarted(BackendError):
    """The backend refused to start a claim, so nothing was done to it."""


def limits(calls: int) -> list[AgentMiddleware[Any, Any]]:
    """Stop the queue agent after this many model calls on its thread, and retry a
    failed call."""
    return [
        ModelCallLimitMiddleware(thread_limit=calls, exit_behavior="error"),
        ModelRetryMiddleware(
            max_retries=graph.MODEL_RETRIES,
            initial_delay=graph.RETRY_DELAY,
            on_failure="error",
        ),
    ]


@contextmanager
def graph_for(claim_id: str, llm: BaseChatModel | None) -> Iterator[CompiledStateGraph]:
    """The claim agent's graph for one piece of work on a claim, with the
    instructions from the backend. The time is recorded however the work ends."""
    work = Work(claim_id)
    try:
        instructions = call_backend("GET", "/api/instructions")["claim"]
        yield claim_graph(claim_id, work, llm or model(), instructions, checkpointer())
    finally:
        work.finish()


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> None:
    """Work a waiting claim on a new thread, until it ends or waits for a sign-off."""
    try:
        call_backend("POST", f"/api/claims/{claim_id}/start", {"thread_id": thread_id})
    except BackendError as error:
        raise NotStarted(str(error)) from error
    with graph_for(claim_id, llm) as work:
        work.invoke(
            first_state(claim_id),
            tracing.claim_config(claim_id, thread_id),
            durability="sync",
        )


def carry_on(claim: dict[str, Any], llm: BaseChatModel | None = None) -> None:
    """Carry on with an unfinished claim, from its last saved step."""
    claim_id, thread_id = claim["claim_id"], claim["thread_id"]
    config = tracing.claim_config(claim_id, thread_id)
    with graph_for(claim_id, llm) as work:
        saved = work.get_state(config)
        if saved.interrupts:  # an unfinished claim isn't held, so it's signed off
            pay_after_sign_off(work, config)
            return
        if saved.next:
            work.invoke(None, config, durability="sync")
        elif saved.created_at is None and claim["decision"] is None:
            work.invoke(first_state(claim_id), config, durability="sync")
        # A sign-off can arrive before the work reaches its pause.
        if work.get_state(config).interrupts and not held(claim_id):
            pay_after_sign_off(work, config)


def pay_after_sign_off(work: CompiledStateGraph, config: RunnableConfig) -> None:
    """Resume the graph from its pause. Only the payment is left, which is safe to
    repeat, so save once at the end: a handler is waiting to see it paid."""
    work.invoke(Command(resume=True), config, durability="exit")


def held(claim_id: str) -> bool:
    """Whether a claim waits for a handler's sign-off."""
    claim = call_backend("GET", f"/api/claims/{claim_id}")
    return claim["status"] == "waiting_for_sign_off"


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
    """Work one waiting claim with a fresh claim agent, and report what became of
    it. A claim that fails before it's decided goes back in the queue, or is left
    for a handler when it has failed before. The line comes from the backend's
    record, never from the agent's own words."""
    problem = NO_DECISION
    try:
        run(claim_id, str(uuid.uuid4()), llm)
    except NotStarted as error:
        return Report(f"{claim_id}  not started: {error}", started=False)
    except Exception as error:  # any failure before a decision is counted
        problem = describe(error)
    return Report(settle(claim_id, problem), started=True)


def finish(claim: dict[str, Any], llm: BaseChatModel | None = None) -> str:
    """Carry on with an unfinished claim, and report what became of it."""
    problem = NO_DECISION
    try:
        carry_on(claim, llm)
    except Exception as error:  # as in attempt
        problem = describe(error)
    return settle(claim["claim_id"], problem)


def settle(claim_id: str, problem: str) -> str:
    """Finish a claim once its agent has ended, and send its trace. If the backend
    refuses or is too slow, say so in the claim's line, so the run goes on. A slow
    backend may have done the work, so the line doesn't say where the claim went."""
    try:
        line = fail_or_pay(claim_id, problem)
    except (BackendError, httpx.ReadTimeout) as error:
        line = f"{claim_id}  not confirmed: {describe(error)}. {SEE_DASHBOARD}"
    tracing.send()
    return line


def fail_or_pay(claim_id: str, problem: str) -> str:
    """Fail a claim left undecided, or pay an approval that wasn't paid."""
    claim = call_backend("GET", f"/api/claims/{claim_id}")
    if claim["decision"] is None:
        return fail(claim_id, problem)
    if problem != NO_DECISION:
        logger.warning("%s failed after its decision: %s", claim_id, problem)
    return outcome(pay_if_due(claim))


def pay_if_due(claim: dict[str, Any]) -> dict[str, Any]:
    """Pay an approval that isn't held or paid. The backend refuses the rest."""
    decision = claim["decision"]
    held_back = claim["status"] == "waiting_for_sign_off"
    if decision["decision"] != "approve" or claim["payment"] or held_back:
        return claim
    path = f"/api/claims/{claim['claim_id']}/payment"
    return call_backend("POST", path, {"amount": decision["payout"]})


def unfinished() -> list[dict[str, Any]]:
    """The claims whose work was stopped, or that were signed off and not paid."""
    return call_backend("GET", "/api/unfinished-claims")


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, or carry on with it if its work was stopped, and report it
    in one line."""
    for claim in unfinished():
        if claim["claim_id"] == claim_id:
            return finish(claim, llm)
    return attempt(claim_id, llm).line


class Queue:
    """One run of the queue: its cap, and the claims it has worked."""

    def __init__(self, cap: int, llm: BaseChatModel | None) -> None:
        self.cap = cap
        self.llm = llm
        self.places = cap
        self.worked: list[str] = []

    def carry_on(self, claim: dict[str, Any]) -> str:
        """Carry on with a claim that a stopped run left, which takes no place."""
        self.worked.append(claim["claim_id"])
        line = finish(claim, self.llm)
        print(line, flush=True)
        return line

    def work(self, claim_id: str) -> str:
        """Work a claim, unless it would take a place beyond the cap. A retry
        of a claim this run worked doesn't take a new place (D-03)."""
        new = claim_id not in self.worked
        if new and not self.places:
            return (
                f"{claim_id}  not started: The run's cap of {self.cap} claims"
                " is reached"
            )
        report = attempt(claim_id, self.llm)
        if report.started and new:
            self.worked.append(claim_id)
            self.places -= 1
        print(report.line, flush=True)
        return report.line

    def missed(self) -> list[str]:
        """The waiting claims the run should still work: those it worked that
        are back in the queue, and enough new ones to fill its places (D-08)."""
        waiting = waiting_claims()
        new = [c for c in waiting if c not in self.worked][: self.places]
        return sorted([c for c in waiting if c in self.worked] + new)


def waiting_claims() -> list[str]:
    """The ids of the claims waiting in the queue."""
    claims = call_backend("GET", "/api/claims")
    return [c["claim_id"] for c in claims if c["status"] == "waiting"]


def work_queue(
    cap: int | None = None,
    llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
) -> str:
    """Run the queue. First carry on with the claims a stopped run left. Then a
    queue agent hands each waiting claim to a fresh claim agent, up to the cap,
    and keeps its to-do list. Print each claim's line as it's worked, then the
    run's summary, and return the summary."""
    stopped = unfinished()
    undecided = [c for c in stopped if c["decision"] is None]
    waiting = waiting_claims()
    if not stopped and not waiting:
        print(NOTHING_WAITING)
        return NOTHING_WAITING
    cap = cap or max(len(waiting) + len(undecided), 1)
    run_id = call_backend("POST", "/api/runs", {"cap": cap, "model": model_name()})[
        "run_id"
    ]
    queue = Queue(cap, claim_llm)
    try:
        carried_on = [queue.carry_on(claim) for claim in stopped]
        if waiting_claims():
            summary = hand_out_claims(queue, run_id, carried_on, llm)
        else:
            summary = "\n".join([CARRIED_ON, *carried_on])
    except Exception as error:  # the run finishes, with the reason it stopped
        summary = f"The run stopped: {describe(error)}"
    call_backend("POST", f"/api/runs/{run_id}/finish", {"summary": summary})
    print(summary)
    return summary


def hand_out_claims(
    queue: Queue, run_id: int, carried_on: list[str], llm: BaseChatModel | None
) -> str:
    """Have the queue agent work the waiting claims, point out any it missed, and
    return its summary."""

    @tool("work_claim")
    def hand_out(claim_id: str) -> str:
        """Work one claim with a fresh claim agent, and get back a one-line
        report of what became of it."""
        # In a context of its own, or the claim's graph would run as a part of the
        # queue agent's, and its trace would lose its session.
        return Context().run(queue.work, claim_id)

    agent = create_agent(
        llm or model(),
        tools=[*queue_tools(run_id), hand_out],
        system_prompt=call_backend("GET", "/api/instructions")["queue"],
        middleware=limits(QUEUE_CALLS + CALLS_PER_PLACE * queue.cap),
        checkpointer=InMemorySaver(),
    )
    config: RunnableConfig = {"configurable": {"thread_id": f"run-{run_id}"}}
    message = f"Run {run_id}. Work the waiting claims, at most {queue.cap} new claims."
    if carried_on:
        message += "\n\n" + "\n".join([CARRIED_ON, *carried_on])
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
            return summary
    return (
        f"{summary}\n\nMissed: {', '.join(missed)} still waiting when the run finished."
    )
