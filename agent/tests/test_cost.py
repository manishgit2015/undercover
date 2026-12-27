"""The cost and time of each piece of work on a claim."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from langchain_core.exceptions import ModelRateLimitError
from langchain_core.messages import AIMessage
from sqlalchemy import select

from agent import graph, main, tools
from agent.tests.test_claim import decide, stub
from agent.tests.test_restart import Killed
from backend.database import engine, model_calls, work


def recorded(table):
    """The rows of a table, in the order they were recorded."""
    with engine().connect() as db:
        rows = db.execute(select(table).order_by(*table.primary_key)).mappings()
        return [dict(row) for row in rows]


def pieces():
    return [(w["claim_id"], w["run_id"], w["seconds"]) for w in recorded(work)]


def costs():
    return [c["cost"] for c in recorded(model_calls)]


def costing(cost, *messages):
    """Give each reply 100 tokens in, 20 out and this cost, as OpenRouter does."""
    for message in messages:
        message.usage_metadata = {
            "input_tokens": 100,
            "output_tokens": 20,
            "total_tokens": 120,
        }
        message.response_metadata = {"token_usage": {"cost": cost}}
    return messages


@pytest.fixture
def clock(monkeypatch):
    """A clock that the test moves. Each model call takes 10 seconds."""

    class Clock:
        now = 1000.0

    monkeypatch.setattr(graph, "RETRY_DELAY", 0)
    monkeypatch.setattr(graph, "clock", lambda: Clock.now)
    original = graph.Work.record

    def record(self, reply):
        Clock.now += 10
        original(self, reply)

    monkeypatch.setattr(graph.Work, "record", record)
    return Clock


@pytest.fixture
def openrouter(monkeypatch):
    """Stands in for OpenRouter on this machine. It gives the replies the test puts
    in the list, and keeps what it's sent."""
    replies, sent = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["content-length"])
            sent.append(json.loads(self.rfile.read(length)))
            body = json.dumps(replies.pop(0)).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            """Keep quiet."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(main, "OPENROUTER_BASE_URL", address)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    yield replies, sent
    server.shutdown()
    server.server_close()


def completion(name, arguments, usage):
    """OpenRouter's reply with one tool call."""
    function = {"name": name, "arguments": json.dumps(arguments)}
    call = {"id": "call-1", "type": "function", "function": function}
    message = {"role": "assistant", "content": None, "tool_calls": [call]}
    return {
        "id": "gen-1",
        "object": "chat.completion",
        "created": 1,
        "model": "openai/gpt-6-luna",
        "choices": [{"index": 0, "finish_reason": "tool_calls", "message": message}],
        "usage": usage,
    }


def test_the_cost_and_tokens_are_kept_as_openrouter_reports_them(client, openrouter):
    replies, sent = openrouter
    usage = {"prompt_tokens": 4321, "completion_tokens": 87, "total_tokens": 4408}
    refer = {"decision": "refer", "payout": 0, "section": "S", "reason": "R."}
    replies += [
        completion("get_claim", {}, usage | {"cost": 0.00047561234}),
        completion("record_decision", refer, usage),
    ]
    assert main.work_claim("CLM-1001") == "CLM-1001  refer  $0.00"
    [piece] = recorded(work)
    first, second = recorded(model_calls)
    assert piece["claim_id"] == "CLM-1001"
    assert first["work_id"] == second["work_id"] == piece["work_id"]
    assert (first["input_tokens"], first["output_tokens"]) == (4321, 87)
    assert first["cost"] == 0.00047561234
    assert second["cost"] is None
    assert sent[0]["model"] == "openai/gpt-6-luna"
    assert sent[0]["reasoning_effort"] == "low"


def test_both_tries_of_a_claim_keep_their_cost_and_time(client, clock):
    first = costing(0.001, decide("refer", 0)[0], AIMessage("Hmm."))
    main.work_claim("CLM-1001", stub(*first))
    main.work_claim("CLM-1001", stub(*costing(0.002, *decide("refer", 0))))
    assert pieces() == [("CLM-1001", None, 20.0), ("CLM-1001", None, 20.0)]
    assert costs() == [0.001, 0.001, 0.002, 0.002]


def test_the_wait_for_a_sign_off_isnt_agent_time(client, clock):
    main.work_claim("CLM-1002", stub(*decide("approve", 1350.0)))
    clock.now += 3 * 24 * 60 * 60
    client.post("/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-01"})
    assert main.work_claim("CLM-1002", stub()).endswith("paid")
    assert pieces() == [("CLM-1002", None, 20.0), ("CLM-1002", None, 0.0)]


def test_a_killed_claim_keeps_its_cost_and_time_up_to_its_last_call(
    client, clock, monkeypatch
):
    """A real kill lets nothing more reach the backend, so nothing does here."""
    original = tools.request

    def request(method, path, body=None):
        if path.endswith("/decision"):
            monkeypatch.setattr(tools, "request", dead)
            raise Killed
        return original(method, path, body)

    def dead(method, path, body=None):
        raise Killed

    monkeypatch.setattr(tools, "request", request)
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", stub(*costing(0.001, *decide("refer", 0))))
    assert pieces() == [("CLM-1001", None, None)]
    assert [(c["cost"], c["seconds"]) for c in recorded(model_calls)] == [
        (0.001, 10.0),
        (0.001, 20.0),
    ]


def test_a_reply_with_no_usage_is_worked_as_usual(client):
    """OpenRouter's client gives None when a provider reports no usage."""
    replies = decide("refer", 0)
    for reply in replies:
        reply.response_metadata = {"token_usage": None}
    assert main.work_claim("CLM-1001", stub(*replies)) == "CLM-1001  refer  $0.00"
    assert costs() == [None, None]


@pytest.fixture
def no_finish(monkeypatch):
    """The backend is too slow to answer when the time of the work is recorded."""
    original = tools.request

    def request(method, path, body=None):
        if path.startswith("/api/work/") and path.endswith("/finish"):
            raise httpx.ReadTimeout("timed out")
        return original(method, path, body)

    monkeypatch.setattr(tools, "request", request)


def test_a_time_that_cant_be_recorded_doesnt_fail_the_claim(client, no_finish):
    line = main.work_claim("CLM-1001", stub(*decide("refer", 0)))
    assert line == "CLM-1001  refer  $0.00"


def test_a_time_that_cant_be_recorded_doesnt_hide_a_rate_limit(
    client, clock, no_finish, monkeypatch
):
    def busy(*args, **kwargs):
        raise ModelRateLimitError("429: Too many requests")

    model = stub()
    monkeypatch.setattr(type(model), "_generate", busy)
    line = main.work_claim("CLM-1001", model)
    assert line.startswith("CLM-1001  left in progress: ModelRateLimitError")
    left = client.get("/api/claims/CLM-1001").json()
    assert (left["status"], left["failures"]) == ("in_progress", 0)
