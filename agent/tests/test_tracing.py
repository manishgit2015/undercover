"""Each claim's work is traced in its own session, and only when it's asked for."""

import importlib.util
import os
from pathlib import Path

import dotenv
import pytest
from langchain_core.callbacks import BaseCallbackHandler

from agent import dispatcher, graph, main, tracing
from agent.tests.swarm import SwarmModel
from agent.tests.test_claim import decide, stub

AGENT = Path(main.__file__).parent


class Recorder(BaseCallbackHandler):
    """Stands in for Langfuse's handler, and keeps everything it's given."""

    def __init__(self):
        self.metadata = []
        self.sessions = []
        self.tags = []
        self.seen = ""

    def on_chain_start(self, serialized, inputs, **kwargs):
        self.metadata.append(kwargs["metadata"])
        if kwargs["parent_run_id"] is None:  # Langfuse takes them from here
            self.sessions.append(kwargs["metadata"].get("langfuse_session_id"))
            self.tags.append(kwargs["metadata"].get("langfuse_tags"))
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
    main.start("CLM-1001", "thread-1", llm=stub(*decide("refer", 0)))
    sessions = {m["langfuse_session_id"] for m in recorder.metadata}
    assert sessions == {"CLM-1001-thread-1"}


def test_a_dispatchs_claims_have_their_own_sessions_and_its_tag(
    client, recorder, monkeypatch
):
    monkeypatch.setattr(main, "model", lambda *_: SwarmModel())
    dispatcher.dispatch(25)
    threads = {
        claim["claim_id"]: client.get(f"/api/claims/{claim['claim_id']}").json()
        for claim in client.get("/api/claims").json()
    }
    assert sorted(recorder.sessions) == sorted(
        f"{claim_id}-{claim['thread_id']}" for claim_id, claim in threads.items()
    )
    assert len(recorder.sessions) == 25
    assert recorder.tags == [["dispatch-1"]] * 25


def test_a_claim_worked_on_its_own_has_no_tag(recorder):
    main.work_claim("CLM-1001", stub(*decide("refer", 0)))
    assert recorder.tags == [[]]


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
