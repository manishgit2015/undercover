"""The UnderCover Agent."""

import io
import logging
import os
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, NamedTuple

import httpx
from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from pydantic import SecretStr

from agent import tracing
from agent.checkpoints import checkpointer
from agent.graph import Work, claim_graph, first_state
from agent.tools import BackendError, call_backend

logger = logging.getLogger(__name__)
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
# The effort of a model that isn't told how hard to think.
UNTOLD = "default"
# Each model call times out after this many seconds.
MODEL_TIMEOUT = 120
NO_DECISION = "The agent ended without a decision"
# What a busy model provider raises. The claim's work can carry on after a wait.
BUSY = (ModelRateLimitError, ModelTimeoutError)
SEE_DASHBOARD = "The dashboard shows what was recorded."


def print_any_character() -> None:
    """Print in UTF-8. Redirected output on Windows is in the ANSI code page by
    default, which can't hold every character a claim or an error may contain. What
    UTF-8 can't hold either, half of a pair of surrogates, is printed as its code."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")


def model(name: str, effort: str) -> ChatOpenAI:
    """A model on OpenRouter, told how hard to think unless it can't be."""
    return ChatOpenAI(
        model=name,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if effort == UNTOLD else effort,
        timeout=MODEL_TIMEOUT,
        max_retries=0,
    )


class Run(NamedTuple):
    """The dispatch or the evaluation that a claim is worked in, with the version of
    the configuration it uses, and the round that asked for it."""

    run_id: int
    kind: str
    version: int
    round_id: int | None = None

    def tag(self) -> str:
        """What finds the run's claims in Langfuse, such as dispatch-7."""
        return f"{self.kind}-{self.run_id}"

    def tags(self) -> list[str]:
        """The run's tag, and its round's."""
        return [self.tag(), *([f"round-{self.round_id}"] if self.round_id else [])]

    def on_copies(self) -> bool:
        """Whether its claims are copies, which nobody carries on after the run."""
        return self.kind == "evaluation"


class NotStarted(BackendError):
    """The backend refused to start a claim, so nothing was done to it."""


class Report(NamedTuple):
    """What became of one try at a claim: its line, and whether it failed and went
    back in the queue."""

    line: str
    again: bool = False


@contextmanager
def graph_for(
    claim_id: str, run: Run | None, llm: BaseChatModel | None
) -> Iterator[CompiledStateGraph]:
    """The claim agent's graph for one piece of work on a claim, built from the run's
    version of the configuration, or the current one. The time is recorded however
    the work ends."""
    work = Work(claim_id, run.run_id if run else None)
    try:
        chosen = run.version if run else "current"
        version = call_backend("GET", f"/api/configurations/{chosen}")
        llm = llm or model(version["model"], version["reasoning_effort"])
        yield claim_graph(claim_id, work, llm, version["instructions"], checkpointer())
    finally:
        work.finish()


def config_for(claim_id: str, thread_id: str, run: Run | None) -> RunnableConfig:
    """The config for work on a claim, tagged with its run and its round."""
    return tracing.config(claim_id, thread_id, run.tags() if run else [])


def start(
    claim_id: str,
    thread_id: str,
    run: Run | None = None,
    llm: BaseChatModel | None = None,
) -> None:
    """Work a waiting claim on a new thread, until it ends or waits for a sign-off."""
    try:
        call_backend("POST", f"/api/claims/{claim_id}/start", {"thread_id": thread_id})
    except BackendError as error:
        raise NotStarted(str(error)) from error
    config = config_for(claim_id, thread_id, run)
    with graph_for(claim_id, run, llm) as agent:
        agent.invoke(first_state(claim_id), config, durability="sync")


def carry_on(
    claim: dict[str, Any], run: Run | None = None, llm: BaseChatModel | None = None
) -> None:
    """Carry on with an unfinished claim, from its last saved step."""
    claim_id = claim["claim_id"]
    config = config_for(claim_id, claim["thread_id"], run)
    with graph_for(claim_id, run, llm) as agent:
        saved = agent.get_state(config)
        if saved.interrupts:  # an unfinished claim isn't held, so it's signed off
            pay_after_sign_off(agent, config)
            return
        # Not saved.next, which leaves out a node that finished just before a stop,
        # though the graph has yet to go on from it.
        if saved.tasks:
            agent.invoke(None, config, durability="sync")
        elif saved.created_at is None and claim["decision"] is None:
            agent.invoke(first_state(claim_id), config, durability="sync")
        # A sign-off can arrive before the work reaches its pause.
        if agent.get_state(config).interrupts and not held(claim_id):
            pay_after_sign_off(agent, config)


def pay_after_sign_off(agent: CompiledStateGraph, config: RunnableConfig) -> None:
    """Resume the graph from its pause. Only the payment is left, which is safe to
    repeat, so save once at the end: a handler is waiting to see it paid."""
    agent.invoke(Command(resume=True), config, durability="exit")


def get_claim(claim_id: str) -> dict[str, Any]:
    """The backend's record of a claim."""
    return call_backend("GET", f"/api/claims/{claim_id}")


def held(claim_id: str) -> bool:
    """Whether a claim waits for a handler's sign-off."""
    return get_claim(claim_id)["status"] == "waiting_for_sign_off"


def due(claim: dict[str, Any]) -> bool:
    """Whether a claim is approved, not held and not paid."""
    decision = claim["decision"]
    approved = decision is not None and decision["decision"] == "approve"
    held_back = claim["status"] == "waiting_for_sign_off"
    return approved and not held_back and not claim["payment"]


def describe(error: BaseException) -> str:
    """A short reason for a failure, for the claim's record and the report."""
    lines = str(error).splitlines()
    return f"{type(error).__name__}: {lines[0] if lines else 'no detail'}"[:300]


def fail(claim_id: str, reason: str) -> Report:
    """Count a failure on a claim, and report where it went."""
    claim = call_backend("POST", f"/api/claims/{claim_id}/fail", {"reason": reason})
    if claim["status"] == "left_for_handler":
        return Report(f"{claim_id}  failed twice, left for a handler: {reason}")
    return Report(f"{claim_id}  failed once, back in the queue: {reason}", again=True)


def outcome(claim: dict[str, Any]) -> str:
    """Report a decided claim in one line: its decision, payout and payment."""
    decision = claim["decision"]
    line = f"{claim['claim_id']}  {decision['decision']}  ${decision['payout']:,.2f}"
    if claim["status"] == "waiting_for_sign_off":
        return f"{line}  waiting for sign-off"
    if claim["payment"] is not None:
        return f"{line}  paid"
    return line


def try_claim(
    claim_id: str, run: Run | None = None, llm: BaseChatModel | None = None
) -> Report:
    """Carry on with a claim whose work was stopped, or start a waiting one with a
    fresh claim agent, and report what became of it. A claim that fails before it's
    decided goes back in the queue, or is left for a handler when it has failed
    before. The line comes from the backend's record, never from the agent's own
    words. A rate limit or a timeout is let through and settles nothing, so the next
    try carries on from the last saved step, as the same attempt."""
    problem = NO_DECISION
    claim = get_claim(claim_id)
    if claim["run_id"] is not None and run is None:
        return Report(f"{claim_id}  not started: it's an evaluation's copy")
    stopped = claim["status"] == "in_progress" or due(claim)
    thread_id = claim["thread_id"] if stopped else str(uuid.uuid4())
    try:
        if stopped:
            carry_on(claim, run, llm)
        else:
            start(claim_id, thread_id, run, llm)
    except NotStarted as error:
        return Report(f"{claim_id}  not started: {error}")
    except BUSY:
        raise
    except Exception as error:  # any other failure before a decision is counted
        problem = describe(error)
    finally:
        tracing.send()
    report = settle(claim_id, problem)
    if run and run.on_copies():
        checkpointer().delete_thread(thread_id)
    return report


def settle(claim_id: str, problem: str) -> Report:
    """Finish a claim once its agent has ended. If the backend refuses or is too
    slow, say so in the claim's line, so the run goes on. A slow backend may have
    done the work, so the line doesn't say where the claim went."""
    try:
        return fail_or_pay(claim_id, problem)
    except (BackendError, httpx.ReadTimeout) as error:
        return Report(f"{claim_id}  not confirmed: {describe(error)}. {SEE_DASHBOARD}")


def fail_or_pay(claim_id: str, problem: str) -> Report:
    """Fail a claim left undecided, or pay an approval that wasn't paid."""
    claim = get_claim(claim_id)
    if claim["decision"] is None:
        return fail(claim_id, problem)
    if problem != NO_DECISION:
        logger.warning("%s failed after its decision: %s", claim_id, problem)
    if due(claim):
        amount = {"amount": claim["decision"]["payout"]}
        claim = call_backend("POST", f"/api/claims/{claim_id}/payment", amount)
    return Report(outcome(claim))


def work(claim_id: str, run: Run) -> None:
    """Work one of a run's claims, and once more if it fails and goes back in the
    queue. Print what became of each try."""
    report = try_claim(claim_id, run)
    print(report.line, flush=True)
    if report.again:
        print(try_claim(claim_id, run).line, flush=True)


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim outside any run, or carry on with it if its work was stopped,
    and report it in one line."""
    try:
        return try_claim(claim_id, llm=llm).line
    except BUSY as error:
        return left_as_it_is(claim_id, error)


def left_as_it_is(claim_id: str, error: BaseException) -> str:
    """Report a claim whose work stopped partway, for the next dispatch to finish."""
    left = "left in progress" if isinstance(error, BUSY) else "not reached"
    return f"{claim_id}  {left}: {describe(error)}"


def leave(claim_id: str, run: Run, error: BaseException) -> None:
    """Leave one of a run's claims as it is, for the next dispatch, so that no error
    stops this run. A copy isn't carried on, so forget its progress."""
    print(left_as_it_is(claim_id, error), flush=True)
    if run.on_copies():
        try:
            checkpointer().delete_thread(get_claim(claim_id)["thread_id"])
        except Exception:
            logger.exception("%s still has saved progress", claim_id)
