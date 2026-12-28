"""The improver, an agent that tries one change to the claim agent in each round.

A handler starts a round. The current version is evaluated first, if it has no scores
yet, and then the improver follows its recipe. It pauses at each proposal until a
handler decides, with its progress saved, so the wait can outlast the service. The
backend keeps every rule: this only runs the work.
"""

import logging
import os
from collections.abc import Callable
from contextvars import Context
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    HumanInTheLoopMiddleware,
    InterruptOnConfig,
    ModelCallLimitMiddleware,
    ModelRequest,
    ModelResponse,
    ModelRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, tool
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from agent import improver_client as client
from agent import main, tracing
from agent.checkpoints import checkpointer
from agent.dispatcher import swarm
from agent.graph import MODEL_RETRIES, RETRY_DELAY
from agent.main import UNTOLD, Run, describe
from agent.tools import BackendError

logger = logging.getLogger(__name__)
MODEL = "openai/gpt-6-luna"
EFFORT = "medium"
# The most model calls in a round, counted across its pauses.
CALL_LIMIT = 30
INSTRUCTIONS = Path(__file__).parent / "instructions" / "improver.md"
FIRST_MESSAGE = "Please carry out one round of your recipe."
# The backend's refusals that the improver can do something about: a proposal that isn't
# allowed, and an evaluation with nothing to test.
UNPROCESSABLE = 422
CONFLICT = 409
LOST = (
    "Its saved progress is gone, so it couldn't carry on from the handler's decision."
)
# What each of the two proposals is to the backend.
KINDS = {"propose_change": "change", "propose_recipe": "recipe"}

Json = dict[str, Any]


class RoundOver(Exception):
    """The round was stopped, so the improver does nothing more."""


class Calls(AgentMiddleware):
    """Records what each model call costs, and makes none once the round is over."""

    def __init__(self, round_id: int) -> None:
        super().__init__()
        self.round_id = round_id

    def wrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], ModelResponse[Any]],
    ) -> ModelResponse[Any]:
        """Call the model for one step. It's told to use one tool at a time, and any
        more in the same reply are dropped, so a handler never gets two proposals."""
        if client.get_round(self.round_id)["stage"] != "improving":
            raise RoundOver
        response = handler(
            request.override(model_settings={"parallel_tool_calls": False})
        )
        for reply in response.result:
            if isinstance(reply, AIMessage):
                client.record_call(self.round_id, reply)
                reply.tool_calls = reply.tool_calls[:1]
        return response


def model() -> BaseChatModel:
    """The improver's model, or the one in MODEL_NAME at its own effort."""
    name = os.getenv("MODEL_NAME")
    return main.model(name, UNTOLD) if name else main.model(MODEL, EFFORT)


def tools_for(round_id: int) -> list[BaseTool]:
    """The improver's four tools, bound to its round. It has no other, so it can't
    change a setting, the models allowed, the labelled sets or the judge."""

    @tool
    def read_results() -> Json:
        """Read how the claim agent is doing: its instructions, its scores, the claims
        it got wrong or explained least well, earlier rounds, our rule, and the models
        allowed."""
        return client.read_results(round_id)

    @tool
    def propose_change(
        instructions: str, model: str, reasoning_effort: str, reason: str
    ) -> str:
        """Propose a new version of the claim agent to a handler, with its instructions
        in full, and a reason in a sentence or two that a handler would understand."""
        version = client.get_round(round_id)["version"]
        return f"Approved, and saved as version {version}. It's in use once it's kept."

    @tool
    def run_evaluation() -> Json | str:
        """Test the version a handler approved on both sets of claims, and learn
        whether our rule kept it or rolled it back."""
        try:
            return evaluate(round_id)
        except BackendError as error:
            if error.status != CONFLICT:
                raise
            return error.reason  # and if the round was stopped, no call follows

    @tool
    def propose_recipe(recipe: str, reason: str) -> str:
        """Propose a new recipe to a handler, in full, for the rounds after this one,
        and a reason in a sentence or two."""
        return "Approved. The next round follows it."

    return [read_results, propose_change, run_evaluation, propose_recipe]


def evaluate(round_id: int) -> Json:
    """Run the evaluations that a round needs next, and return what they showed. Each
    runs in a context of its own, or its traces would lose their sessions."""
    planned = client.begin_evaluations(round_id)
    if planned["refused"]:
        return {"kept": False, "why": planned["refused"]}
    for claim_set in planned["claim_sets"]:
        created = client.create_evaluation(round_id, claim_set)
        run = Run(created["run_id"], "evaluation", created["version"], round_id)
        claim_ids = created["claim_ids"]
        Context().run(swarm, run, created["agents"], lambda ids=claim_ids: ids)
    return client.record_scores(round_id)


def improver(found: Json) -> CompiledStateGraph:
    """Build the improver for a round, with the recipe that the round follows."""
    round_id = found["round_id"]
    recipe = client.get_recipe(found["recipe_version"])
    text = INSTRUCTIONS.read_text(encoding="utf-8")
    pause = InterruptOnConfig(allowed_decisions=["approve", "reject", "respond"])
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        ModelCallLimitMiddleware(thread_limit=CALL_LIMIT),
        Calls(round_id),
        ModelRetryMiddleware(
            max_retries=MODEL_RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
        ),
        HumanInTheLoopMiddleware(interrupt_on=dict.fromkeys(KINDS, pause)),
    ]
    return create_agent(
        model=model(),
        tools=tools_for(round_id),
        system_prompt=text.replace("{recipe}", recipe.strip()),
        middleware=middleware,
        checkpointer=checkpointer(),
    )


def name(round_id: int) -> str:
    """What a round is called in Langfuse, such as round-3."""
    return f"round-{round_id}"


def config_for(found: Json) -> RunnableConfig:
    """The config for the improver's work on a round, all in one Langfuse session."""
    called = name(found["round_id"])
    return tracing.config(called, found["thread_id"], [called])


def paused(found: Json) -> bool:
    """Whether a round's pause is saved. Without it, LangGraph would take a handler's
    decision as the start of a new conversation, and call the model."""
    return bool(improver(found).get_state(config_for(found)).interrupts)


def put_to_handler(round_id: int, request: Json) -> str | None:
    """Put a proposal to a handler, or return why the backend refused it."""
    try:
        client.propose(round_id, KINDS[request["name"]], request["args"])
    except BackendError as error:
        if error.status != UNPROCESSABLE:
            raise
        return f"{error.reason} No handler has seen it, so change it and try again."
    return None


def work(found: Json, given: Any) -> bool:
    """Give the improver its first message or a decision, and let it work until it
    waits for a handler. Return whether it does, or has ended."""
    agent, config = improver(found), config_for(found)
    while True:
        reached = agent.invoke(given, config, durability="sync")
        if "__interrupt__" not in reached:
            return False
        [request] = reached["__interrupt__"][0].value["action_requests"]
        refused = put_to_handler(found["round_id"], request)
        if refused is None:
            return True
        given = resume({"type": "respond", "message": refused})


def resume(decision: Json) -> Command[Any]:
    """What carries the improver on from its pause."""
    return Command(resume={"decisions": [decision]})


def begin(found: Json) -> None:
    """Work a new round, from its first evaluations, until it waits or ends."""
    carry_out(found, lambda: first(found))


def first(found: Json) -> bool:
    """Evaluate the current version if it needs it, then start the improver."""
    evaluate(found["round_id"])
    if client.get_round(found["round_id"])["stage"] != "improving":
        raise RoundOver
    message = {"role": "user", "content": FIRST_MESSAGE}
    return work(found, {"messages": [message]})


def decided(found: Json, proposal: Json) -> None:
    """Carry on with a round once a handler's decision is recorded."""
    decision = {"type": "approve"}
    if not proposal["approved"]:
        decision = {"type": "reject", "message": proposal["rejection"]}
    carry_out(found, lambda: work(found, resume(decision)))


def carry_out(found: Json, do: Callable[[], bool]) -> None:
    """Do a round's work, and finish it once the improver ends. Work that fails stops
    the round, with the reason."""
    round_id = found["round_id"]
    try:
        if do():
            return
        client.finish_round(round_id)
    except Exception as error:
        reason = describe(error)
        if client.abandon_round(round_id, reason)["ended_why"] == reason:
            logger.exception("Round %s failed", round_id)
    finally:
        tracing.send()
    checkpointer().delete_thread(found["thread_id"])
