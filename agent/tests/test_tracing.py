"""Each claim's work is traced in its own session, and only when it's asked for."""

import importlib.util
import os
from pathlib import Path

import dotenv
import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage

from agent import graph, main, tracing
from agent.tests.test_claim import decide, stub
from agent.tests.test_queue import stub as queue_stub
from agent.tests.test_queue import work

AGENT = Path(main.__file__).parent


class Recorder(BaseCallbackHandler):
    """Stands in for Langfuse's handler, and keeps everything it's given."""

    def __init__(self):
        self.metadata = []
        self.sessions = []
        self.seen = ""

    def on_chain_start(self, serialized, inputs, **kwargs):
        self.metadata.append(kwargs["metadata"])
        if kwargs["parent_run_id"] is None:  # Langfuse takes the session from here
            self.sessions.append(kwargs["metadata"].get("langfuse_session_id"))
        self.seen += repr((serialized, inputs, kwargs))

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self.seen += repr((serialized, messages, kwargs))

    def on_llm_error(self, error, **kwargs):
        self.seen += repr((error, kwargs))


@pytest.fixture
def recorder(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(tracing, "handlers", lambda: [recorder])
    return recorder


def refuse(*args, **kwargs):
    raise AssertionError("Langfuse was used without its keys")


def test_nothing_is_traced_without_the_keys(monkeypatch):
    monkeypatch.setattr(tracing, "CallbackHandler", refuse)
    monkeypatch.setattr(tracing, "get_client", refuse)
    assert main.work_claim("CLM-1001", stub(*decide("refer", 0))).endswith("$0.00")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    assert tracing.handlers() == []


class Client:
    """Stands in for Langfuse's client, and counts what it's told to send."""

    sent = 0

    def flush(self):
        Client.sent += 1


def test_the_keys_turn_tracing_on(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    monkeypatch.setattr(tracing, "CallbackHandler", Recorder)
    monkeypatch.setattr(tracing, "get_client", Client)
    monkeypatch.setattr(Client, "sent", 0)
    first, second = tracing.handlers(), tracing.handlers()
    assert isinstance(first[0], Recorder)
    assert first[0] is not second[0]
    main.work_claim("CLM-1001", stub(*decide("refer", 0)))
    assert Client.sent == 1


def test_a_claims_work_is_one_session(client, recorder):
    main.run("CLM-1001", "thread-1", stub(*decide("refer", 0)))
    sessions = {m["langfuse_session_id"] for m in recorder.metadata}
    assert sessions == {"CLM-1001-thread-1"}


def test_a_claim_worked_from_the_queue_has_its_own_session(client, recorder):
    llm = queue_stub(work("CLM-1001"), AIMessage("Done."))
    main.work_queue(cap=1, llm=llm, claim_llm=stub(*decide("refer", 0)))
    thread_id = client.get("/api/claims/CLM-1001").json()["thread_id"]
    assert recorder.sessions == [f"CLM-1001-{thread_id}"]


def test_the_keys_stay_out_of_the_trace(client, recorder, monkeypatch):
    keys = {
        "OPENROUTER_API_KEY": "sk-or-sentinel-0123456789",
        "LANGFUSE_SECRET_KEY": "sk-lf-sentinel-0123456789",
    }
    for name, value in keys.items():
        monkeypatch.setenv(name, value)
    # The real model client, sent to a port on this machine that nothing uses.
    monkeypatch.setattr(main, "OPENROUTER_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(graph, "RETRY_DELAY", 0)
    assert "Connection error" in main.work_claim("CLM-1001")
    assert "ChatOpenAI" in recorder.seen
    assert not [value for value in keys.values() if value in recorder.seen]


def test_importing_the_agent_loads_no_settings(monkeypatch):
    """The tests must never see .env, which holds real keys and the database."""
    loaded = []
    monkeypatch.setattr(dotenv, "load_dotenv", lambda **kwargs: loaded.append(kwargs))
    before = dict(os.environ)
    for path in AGENT.glob("*.py"):
        spec = importlib.util.spec_from_file_location(f"fresh_{path.stem}", path)
        assert spec is not None
        assert spec.loader is not None
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
    assert loaded == []
    assert dict(os.environ) == before
