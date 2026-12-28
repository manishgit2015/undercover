"""Traces of the agent's work on each claim, and of the improver's on each round, in
Langfuse when its keys are set."""

import os

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.runnables import RunnableConfig
from langfuse import get_client
from langfuse.langchain import CallbackHandler


def enabled() -> bool:
    """Whether Langfuse's keys are set."""
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def handlers() -> list[BaseCallbackHandler]:
    """A new handler for one piece of work, so work that carries on after a
    pause is a trace of its own."""
    return [CallbackHandler()] if enabled() else []


def config(name: str, thread_id: str, tags: list[str]) -> RunnableConfig:
    """The config for work on a claim or a round: its thread, the Langfuse session that
    all the work on that thread goes in, and the tags that find a whole run's or
    round's."""
    return {
        "configurable": {"thread_id": thread_id},
        "callbacks": handlers(),
        "metadata": {
            "langfuse_session_id": f"{name}-{thread_id}",
            "langfuse_tags": tags,
        },
        "run_name": name,
    }


def send() -> None:
    """Send what's been traced, so a process that ends loses nothing."""
    if enabled():
        get_client().flush()
