"""The judge: what it's asked, what its answers mean, and what happens when it fails or
is slow. A small server of the tests' own answers in place of OpenRouter."""

import json
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Barrier, Thread
from typing import Any

import pytest
from sqlalchemy import event, func, select

from backend import judge
from backend.database import engine
from backend.evaluations import grades
from backend.models import JudgedGrade
from backend.tests.test_evaluations import create, get
from backend.tests.test_runs import finish
from backend.tests.test_workflow import decide, start

KEY = "sk-or-judge-0123456789"
STATE = {
    "handler": {"decision": "approve", "reason": "Late.", "reference": "Section 3"},
    "agent": {"decision": "approve", "reason": "Very late.", "section": "Section 3"},
}
# The score is nearest to a B, and the most likely grade is an A.
ANSWER = {
    "model": judge.JEV,
    "answers": {
        "grade": {
            "type": "score",
            "score": 1.9,
            "probabilities": {"0": 0.3, "1": 0.05, "2": 0.1, "3": 0.55},
        },
        "same_grounds": {"type": "noul", "noul": 0.9},
        "same_section": {"type": "noul", "noul": 0.2},
    },
    "usage": {"input_tokens": 400, "output_tokens": 3, "cost": 0.00004},
}


# The call itself, which conftest.py replaces for every other test.
ASK = judge.ask


@pytest.fixture
def real(monkeypatch, asked):
    """Use the real call, against a server that answers as the test says."""
    monkeypatch.setattr(judge, "ask", ASK)
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    judge.openrouter.cache_clear()
    yield
    judge.openrouter.cache_clear()


@contextmanager
def server(answer):
    """OpenRouter, answering each request with the function given, which can write to
    the response itself. Yields the requests it gets."""
    requests: list[tuple[str, str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers["Authorization"], body))
            answer(self)

        def log_message(self, format, *args):
            """Say nothing."""

    running = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    running.daemon_threads = True
    Thread(target=running.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{running.server_port}", requests
    running.shutdown()


def reply(handler, status=200, body: Any = ANSWER):
    """Answer a request with JSON."""
    data = json.dumps(body).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


@pytest.mark.usefixtures("real")
def test_the_letter_is_the_most_likely_one_not_the_nearest(monkeypatch):
    with server(reply) as (address, requests):
        monkeypatch.setattr(judge, "JUDGE_URL", address)
        graded = judge.ask(STATE)
    assert graded == JudgedGrade(
        score=1.9, letter="A", same_grounds=0.9, same_section=0.2, cost=0.00004
    )
    [(path, key, body)] = requests
    assert (path, key) == ("/api/alpha/decisions", f"Bearer {KEY}")
    assert (body["model"], body["state"]) == (judge.JEV, STATE)
    assert body["questions"] == judge.QUESTIONS


@pytest.mark.usefixtures("real")
def test_25_claims_are_graded_at_once(monkeypatch):
    """No request is answered until all 25 have arrived."""
    together = Barrier(25)

    def wait(handler):
        together.wait(timeout=10)
        reply(handler)

    with server(wait) as (address, requests):
        monkeypatch.setattr(judge, "JUDGE_URL", address)
        graded = judge.grade({f"CLM-{n}": STATE for n in range(25)})
    assert len(graded) == len(requests) == 25


@pytest.mark.usefixtures("real")
def test_a_failed_call_isnt_tried_again_and_quotes_nothing(monkeypatch, caplog):
    def fail(handler):
        reply(handler, 500, {"error": {"code": 500, "message": "Late. Broken"}})

    with server(fail) as (address, requests):
        monkeypatch.setattr(judge, "JUDGE_URL", address)
        assert judge.grade({"CLM-1001": STATE}) == {}
    assert len(requests) == 1
    assert "CLM-1001 wasn't graded" in caplog.text
    assert "Late." not in caplog.text
    assert KEY not in caplog.text


def say_nothing(handler):
    """Never answer."""
    time.sleep(5)


def trickle(handler):
    """Send a byte at a time, which starts the client's limit again each time."""
    handler.send_response(200)
    handler.send_header("Content-Length", "1000")
    handler.end_headers()
    for _ in range(50):
        handler.wfile.write(b" ")
        time.sleep(0.1)


@pytest.mark.usefixtures("real")
@pytest.mark.parametrize("slow", [say_nothing, trickle])
def test_a_judge_that_never_answers_doesnt_hold_up_an_evaluation(
    client, monkeypatch, slow
):
    assert judge.CALL_SECONDS < judge.ALL_SECONDS < 20
    monkeypatch.setattr(judge, "ALL_SECONDS", 0.5)
    run_id, copies = five(client)
    with server(slow) as (address, _):
        monkeypatch.setattr(judge, "JUDGE_URL", address)
        began = time.monotonic()
        assert finish(client, run_id).status_code == 200
        assert time.monotonic() - began < 3
    evaluation = get(client, run_id)
    assert (evaluation["status"], evaluation["measures"]["grade"]) == ("finished", None)


def five(client, decided=5):
    """An evaluation of the tiny five, with the first few decided."""
    evaluation = create(client, "held_out", tiny=True)
    for copy in evaluation["claim_ids"][:decided]:
        start(client, copy)
        decide(client, copy, "approve", 420.0)
    return evaluation["run_id"], evaluation["claim_ids"]


def test_the_judge_sees_both_explanations_and_nothing_else(client, asked):
    run_id, _ = five(client, decided=1)
    finish(client, run_id)
    [state] = asked
    assert set(state["handler"]) == {"decision", "reason", "reference"}
    assert all(state["handler"].values())
    assert state["agent"] == {
        "decision": "approve",
        "reason": "The delay was covered.",
        "section": "Section 3, Trip Delay",
    }


def test_an_undecided_claim_gets_an_f_without_a_call(client, asked):
    run_id, _ = five(client, decided=3)
    finish(client, run_id)
    assert len(asked) == 3
    evaluation = get(client, run_id)
    assert evaluation["measures"]["grade"] == pytest.approx(3 * 1.9 / 5)
    assert evaluation["judge_cost"] == pytest.approx(0.0003)
    assert evaluation["cost"] is None  # the claim agents' cost is apart
    first, *_, last = evaluation["claims"]
    assert first["grade"] == {
        "score": 1.9,
        "letter": "B",
        "same_grounds": 0.8,
        "same_section": 0.4,
    }
    assert (last["grade"]["score"], last["grade"]["letter"]) == (0, "F")


def test_a_claim_that_couldnt_be_graded_is_left_out(client, monkeypatch, asked):
    graded, calls = judge.ask, iter(range(5))

    def ask(state):
        if next(calls) == 0:
            raise TimeoutError
        return graded(state)

    monkeypatch.setattr(judge, "ask", ask)
    run_id, _ = five(client)
    finish(client, run_id)
    evaluation = get(client, run_id)
    assert evaluation["measures"]["grade"] == pytest.approx(1.9)
    assert [c["grade"] for c in evaluation["claims"]].count(None) == 1


def test_a_run_with_nothing_graded_has_no_grade(client, monkeypatch):
    """Not even from the claim the agent didn't decide, which would make it an F."""

    def ask(state):
        raise TimeoutError

    monkeypatch.setattr(judge, "ask", ask)
    run_id, _ = five(client, decided=4)
    finish(client, run_id)
    evaluation = get(client, run_id)
    assert evaluation["measures"]["grade"] is None
    assert evaluation["claims"][-1]["grade"]["letter"] == "F"


def test_a_free_model_has_no_judge(client, monkeypatch, asked):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    run_id, _ = five(client, decided=4)
    finish(client, run_id)
    evaluation = get(client, run_id)
    assert asked == []
    assert (evaluation["measures"]["grade"], evaluation["judge_cost"]) == (None, None)
    assert {str(claim["grade"]) for claim in evaluation["claims"]} == {"None"}


def test_no_connection_is_held_while_the_judge_works(client, monkeypatch):
    graded, held, seen = judge.ask, [], []
    event.listen(engine(), "checkout", lambda *_: held.append(1))
    event.listen(engine(), "checkin", lambda *_: held.pop())

    def ask(state):
        seen.append(len(held))
        return graded(state)

    monkeypatch.setattr(judge, "ask", ask)
    run_id, _ = five(client)
    finish(client, run_id)
    assert seen == [0] * 5


def test_a_run_stopped_while_its_judged_keeps_what_was_paid_for(client, monkeypatch):
    graded = judge.ask

    def ask(state):
        client.post("/api/runs/stop")
        return graded(state)

    monkeypatch.setattr(judge, "ask", ask)
    run_id, _ = five(client, decided=1)
    assert finish(client, run_id).status_code == 409
    assert get(client, run_id)["status"] == "stopped"
    with engine().connect() as db:
        count = db.execute(select(func.count()).select_from(grades)).scalar_one()
    assert count == 5
    assert get(client, run_id)["measures"] is None


def test_only_an_evaluation_is_graded(client, asked):
    run_id = client.post("/api/dispatches", json={"agents": 1}).json()["run_id"]
    start(client, "CLM-1001")
    client.post(f"/api/runs/{run_id}/claims", json={"claim_ids": ["CLM-1001"]})
    decide(client, "CLM-1001", "approve", 420.0)
    assert finish(client, run_id).status_code == 200
    assert asked == []
