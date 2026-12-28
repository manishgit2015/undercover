"""A dispatch: up to N claim agents at once, rate limits, failures and restarts. The
model is a stub, with a script for each claim."""

import sqlite3
import threading
from contextlib import closing
from typing import Any

import httpx
import pytest
from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langchain_core.messages import AIMessage
from sqlalchemy import select

from agent import dispatcher, graph, main, tools
from agent.tests.swarm import SwarmModel, decide, give_up
from agent.tests.test_agent import call
from agent.tests.test_restart import Killed
from backend.database import engine, work
from backend.tests.test_configurations import add_version


@pytest.fixture(autouse=True)
def quick_retries(monkeypatch):
    monkeypatch.setattr(graph, "RETRY_DELAY", 0)
    monkeypatch.setattr(dispatcher, "FIRST_WAIT", 0.01)


@pytest.fixture
def model(monkeypatch):
    model = SwarmModel()
    monkeypatch.setattr(main, "model", lambda *_: model)
    return model


@pytest.fixture
def waiting(database):
    """Leave only the claims named waiting in the queue."""

    def leave(*claim_ids):
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE claims SET status = 'decided'")
            db.executemany(
                "UPDATE claims SET status = 'waiting' WHERE claim_id = ?",
                [(claim_id,) for claim_id in claim_ids],
            )

    return leave


def claim(client, claim_id):
    return client.get(f"/api/claims/{claim_id}").json()


def latest(client):
    return client.get("/api/dispatches/latest").json()


def threads(claim_id):
    """The thread of each piece of work on a claim, in order."""
    query = select(work.c.thread_id).where(work.c.claim_id == claim_id)
    with engine().connect() as db:
        return list(db.execute(query.order_by(work.c.work_id)).scalars())


def busy():
    """What a rate-limited claim agent raises: its call fails three times quickly."""
    return [ModelRateLimitError("429: Too many requests")] * (graph.MODEL_RETRIES + 1)


def test_a_dispatch_works_every_waiting_claim(client, model, waiting, capsys):
    waiting("CLM-1001", "CLM-1002", "CLM-1003")
    model.scripts["CLM-1001"] = decide("approve", 420.0)
    model.scripts["CLM-1002"] = decide("approve", 1350.0)
    dispatcher.dispatch(2)

    assert sorted(capsys.readouterr().out.splitlines()) == [
        "CLM-1001  approve  $420.00  paid",
        "CLM-1002  approve  $1,350.00  waiting for sign-off",
        "CLM-1003  refer  $0.00",
    ]
    run = latest(client)
    assert (run["status"], run["agents"]) == ("finished", 2)
    assert (run["model"], run["reasoning_effort"]) == ("openai/gpt-6-luna", "low")
    assert run["version"] == 1
    assert run["summary"] == {
        "approved": 2,
        "declined": 0,
        "referred": 1,
        "waiting_for_sign_off": [{"claim_id": "CLM-1002", "payout": 1350.0}],
        "left_for_handler": [],
        "in_progress": [],
        "waiting": [],
    }


def test_another_model_runs_with_no_reasoning_effort(
    client, model, waiting, monkeypatch
):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    waiting("CLM-1003")
    dispatcher.dispatch(1)
    run = latest(client)
    assert (run["model"], run["reasoning_effort"]) == ("openrouter/free", "default")


def test_a_runs_claim_agents_are_built_from_its_version(
    client, model, waiting, monkeypatch
):
    changed: dict[str, Any] = {
        "instructions": "Refer every claim.",
        "model": "google/gemini-3.5-flash-lite",
        "reasoning_effort": "minimal",
    }
    add_version(**changed)
    built = []
    monkeypatch.setattr(main, "model", lambda *told: built.append(told) or model)
    waiting("CLM-1003")
    dispatcher.dispatch(1)
    run = latest(client)
    assert run["version"] == 2
    assert built == [(changed["model"], changed["reasoning_effort"])]
    _, messages = model.prompts[0]
    assert messages[0].content == changed["instructions"]


def test_no_more_than_n_claims_are_worked_at_once(client, model, waiting, monkeypatch):
    """Twelve claims, three at once. A claim can't get past its first model call until
    three are being worked, so fewer than three at the busiest would fail too."""
    ids = [f"CLM-{number}" for number in range(1001, 1013)]
    waiting(*ids)
    three, lock = threading.Barrier(3), threading.Lock()
    at_work, busiest, met = set(), [], set()

    def on_call(claim_id):
        if claim_id not in met:
            met.add(claim_id)
            three.wait(timeout=20)

    original = main.try_claim

    def try_claim(claim_id, run):
        with lock:
            at_work.add(claim_id)
            busiest.append(len(at_work))
        try:
            return original(claim_id, run)
        finally:
            with lock:
                at_work.remove(claim_id)

    model.on_call = on_call
    monkeypatch.setattr(main, "try_claim", try_claim)
    dispatcher.dispatch(3)
    assert max(busiest) == 3
    assert latest(client)["summary"]["referred"] == 12


def test_the_oldest_claim_submitted_goes_first(client, model, waiting, database):
    """Claims in progress and waiting ones are in one order."""
    main.start("CLM-1004", "t-4", llm=SwarmModel(scripts={"CLM-1004": give_up()}))
    ids = ("CLM-1001", "CLM-1002", "CLM-1003")
    waiting(*ids)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE claims SET status='in_progress' WHERE claim_id='CLM-1004'")
        for claim_id, day in zip(
            (*ids, "CLM-1004"), ("20", "10", "10", "15"), strict=True
        ):
            db.execute(
                "UPDATE claims SET record = json_set(record, '$.submitted_on', ?)"
                " WHERE claim_id = ?",
                (f"2026-06-{day}", claim_id),
            )
    dispatcher.dispatch(1)
    order = ["CLM-1002", "CLM-1003", "CLM-1004", "CLM-1001"]
    assert [c["claim_id"] for c in latest(client)["claims"]] == order
    assert list(dict.fromkeys(c for c, _ in model.prompts)) == [
        "CLM-1002",
        "CLM-1003",
        # Its agent had ended with no decision, so it fails and is tried again.
        "CLM-1004",
        "CLM-1001",
    ]


@pytest.mark.parametrize("error", [ModelRateLimitError, ModelTimeoutError])
def test_a_busy_provider_makes_a_claim_wait_and_carry_on(client, model, waiting, error):
    waiting("CLM-1001")
    first, second = decide("approve", 420.0)
    model.scripts["CLM-1001"] = [first, *[error("Busy")] * 6, second]
    dispatcher.dispatch(3)

    done = claim(client, "CLM-1001")
    assert (done["failures"], done["payment"]["amount"]) == (0, 420.0)
    # Three pieces of work on one thread, and the first reply isn't asked for again.
    assert threads("CLM-1001") == [done["thread_id"]] * 3
    assert model.asked("CLM-1001") == 8
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [s["content"] for s in steps].count("get_claim()") == 1


def test_a_provider_that_stays_busy_leaves_the_claim_for_the_next_dispatch(
    client, model, waiting, capsys
):
    waiting("CLM-1001", "CLM-1002", "CLM-1003")
    first, second = decide("approve", 420.0)
    model.scripts["CLM-1001"] = [first, *busy() * dispatcher.TRIES, second]
    dispatcher.dispatch(3)

    assert "CLM-1001  left in progress: ModelRateLimitError" in capsys.readouterr().out
    left, run = claim(client, "CLM-1001"), latest(client)
    assert (left["status"], left["failures"]) == ("in_progress", 0)
    assert (run["status"], run["summary"]["referred"]) == ("finished", 2)
    assert run["summary"]["in_progress"] == ["CLM-1001"]

    dispatcher.dispatch(3)
    done = claim(client, "CLM-1001")
    assert (done["status"], done["thread_id"]) == ("decided", left["thread_id"])
    assert (done["failures"], done["payment"]["amount"]) == (0, 420.0)
    assert [c["claim_id"] for c in latest(client)["claims"]] == ["CLM-1001"]


def test_a_failed_claim_is_tried_once_more_in_the_same_dispatch(
    client, model, waiting, capsys
):
    waiting("CLM-1001", "CLM-1003")
    model.scripts["CLM-1001"] = give_up() + decide("approve", 420.0)
    dispatcher.dispatch(1)
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001  failed once, back in the queue: The agent ended without a decision",
        "CLM-1001  approve  $420.00  paid",
        "CLM-1003  refer  $0.00",
    ]
    first, second = threads("CLM-1001")
    assert first != second
    assert claim(client, "CLM-1001")["failures"] == 1


def test_a_claim_that_fails_twice_is_left_for_a_handler(client, model, waiting):
    waiting("CLM-1001", "CLM-1003")
    model.scripts["CLM-1001"] = give_up() + give_up() + decide()
    dispatcher.dispatch(2)
    left = claim(client, "CLM-1001")
    assert (left["status"], left["failures"]) == ("left_for_handler", 2)
    summary = latest(client)["summary"]
    assert (summary["left_for_handler"], summary["referred"]) == (["CLM-1001"], 1)
    assert model.asked("CLM-1001") == 4


def test_a_claim_that_failed_in_an_earlier_dispatch_gets_one_try(
    client, model, waiting
):
    waiting("CLM-1001")
    main.work_claim("CLM-1001", SwarmModel(scripts={"CLM-1001": give_up()}))
    model.scripts["CLM-1001"] = give_up() + decide()
    dispatcher.dispatch(1)
    assert claim(client, "CLM-1001")["status"] == "left_for_handler"


def test_a_rate_limit_on_the_second_try_carries_that_try_on(client, model, waiting):
    waiting("CLM-1001")
    model.scripts["CLM-1001"] = [*give_up(), *busy(), *decide("approve", 420.0)]
    dispatcher.dispatch(1)
    done = claim(client, "CLM-1001")
    assert (done["failures"], done["payment"]["amount"]) == (1, 420.0)
    assert threads("CLM-1001")[1:] == [done["thread_id"]] * 2


def test_the_next_dispatch_finishes_what_a_killed_one_left(client, model, waiting):
    """Three claims are killed at different points: after a step, as a decision was
    recorded, and before an approval was paid."""
    waiting("CLM-1001", "CLM-1002", "CLM-1003", "CLM-1004")
    for claim_id, path in (
        ("CLM-1001", None),
        ("CLM-1002", "/decision"),
        ("CLM-1003", "/decision"),
    ):
        script = decide("approve", 420.0)
        if path is None:
            script[1] = Killed()
        with pytest.MonkeyPatch.context() as patched:
            if path:
                kill_after(patched, path)
            with pytest.raises(Killed):
                main.work_claim(claim_id, SwarmModel(scripts={claim_id: script}))
    before = {c: claim(client, c)["thread_id"] for c in ("CLM-1001", "CLM-1002")}
    model.scripts["CLM-1001"] = decide("approve", 420.0)[1:]
    dispatcher.dispatch(4)

    for claim_id, thread_id in before.items():
        done = claim(client, claim_id)
        assert (done["thread_id"], done["failures"]) == (thread_id, 0)
        assert (done["status"], done["payment"]["amount"]) == ("decided", 420.0)
    assert {c for c, _ in model.prompts} == {"CLM-1001", "CLM-1004"}
    assert latest(client)["summary"]["approved"] == 3


def kill_after(patched, path):
    """Kill the agent just after the backend has done what it asked for."""
    original = tools.request

    def request(method, url, body=None):
        response = original(method, url, body)
        if url.endswith(path):
            raise Killed
        return response

    patched.setattr(tools, "request", request)


def test_a_dispatch_leaves_a_claim_the_service_is_paying(client, model, waiting):
    waiting("CLM-1002", "CLM-1003")
    model.scripts["CLM-1002"] = decide("approve", 1350.0)
    main.work_claim("CLM-1002")
    client.post("/api/claims/CLM-1002/sign-off")
    dispatcher.dispatch(1, {"CLM-1002"})
    assert [c["claim_id"] for c in latest(client)["claims"]] == ["CLM-1003"]
    assert claim(client, "CLM-1002")["payment"] is None
    dispatcher.dispatch(1)
    assert claim(client, "CLM-1002")["payment"]["amount"] == 1350.0


def test_a_claim_that_cant_be_settled_doesnt_stop_the_dispatch(
    client, model, waiting, database, capsys
):
    """An approval of $0.00, which can't be paid or decided again, from before the
    backend refused one. Every dispatch finds it unfinished, and goes on."""
    waiting("CLM-1001", "CLM-1003")
    model.scripts["CLM-1001"] = decide("approve", 420.0)
    main.work_claim("CLM-1001")
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("DELETE FROM payments")
        db.execute("UPDATE decisions SET payout = 0")
    dispatcher.dispatch(1)
    first, second = capsys.readouterr().out.splitlines()
    assert first.startswith("CLM-1001  not confirmed: BackendError: 422")
    assert first.endswith(main.SEE_DASHBOARD)
    assert second == "CLM-1003  refer  $0.00"
    assert latest(client)["status"] == "finished"


def test_a_claim_changed_behind_the_dispatch_doesnt_stop_it(
    client, model, waiting, capsys
):
    """Someone returns a claim to the queue while its agent is working it."""
    waiting("CLM-1001", "CLM-1003")
    model.scripts["CLM-1001"] = [AIMessage("Hmm.")]

    def on_call(claim_id):
        if claim_id == "CLM-1001":
            client.post("/api/claims/CLM-1001/return")

    model.on_call = on_call
    dispatcher.dispatch(1)
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001  not confirmed: BackendError: 409: Claim CLM-1001 is not in"
        f" progress, or has been decided. {main.SEE_DASHBOARD}",
        "CLM-1003  refer  $0.00",
    ]
    assert latest(client)["summary"]["waiting"] == ["CLM-1001"]


@pytest.mark.parametrize("counted", [False, True])
def test_a_slow_reply_as_a_claim_is_settled_doesnt_stop_the_dispatch(
    model, waiting, monkeypatch, capsys, counted
):
    """The claim's second failure gets no answer in time, whether or not the backend
    counted it, so its line promises nothing about where the claim went."""
    waiting("CLM-1001", "CLM-1003")
    model.scripts["CLM-1001"] = give_up() + give_up()
    main.work_claim("CLM-1001")
    original = tools.request

    def request(method, path, body=None):
        if path.endswith("/fail"):
            monkeypatch.setattr(tools, "request", original)
            if counted:
                original(method, path, body)
            raise httpx.ReadTimeout("timed out")
        return original(method, path, body)

    monkeypatch.setattr(tools, "request", request)
    capsys.readouterr()
    dispatcher.dispatch(1)
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001  not confirmed: ReadTimeout: timed out. The dashboard shows"
        " what was recorded.",
        "CLM-1003  refer  $0.00",
    ]
    after = main.get_claim("CLM-1001")
    assert (after["status"], after["failures"]) == (
        ("left_for_handler", 2) if counted else ("in_progress", 1)
    )


def test_an_error_outside_the_claims_work_doesnt_stop_the_dispatch(
    client, model, waiting, monkeypatch, capsys
):
    waiting("CLM-1001", "CLM-1003")
    original = main.get_claim

    def get_claim(claim_id):
        if claim_id == "CLM-1001":
            raise httpx.ConnectError("Connection refused")
        return original(claim_id)

    monkeypatch.setattr(main, "get_claim", get_claim)
    dispatcher.dispatch(2)
    assert "CLM-1001  not reached: ConnectError" in capsys.readouterr().out
    assert latest(client)["summary"]["referred"] == 1


def test_nothing_waiting_finishes_at_once(client, model, waiting):
    waiting()
    dispatcher.dispatch(3)
    run = latest(client)
    assert (run["status"], run["claims"]) == ("finished", [])
    assert model.prompts == []


def test_the_cost_and_time_of_every_try_are_the_dispatchs(client, model, waiting):
    waiting("CLM-1001", "CLM-1003")
    script = give_up() + decide("refer")
    for reply in script:
        reply.response_metadata = {"token_usage": {"cost": 0.0011}}
    model.scripts["CLM-1001"] = script
    dispatcher.dispatch(1)
    run = latest(client)
    first, second = run["claims"]
    assert first["cost"] == pytest.approx(0.0044)
    assert second["cost"] is None
    assert run["cost"] == pytest.approx(0.0044)
    assert first["seconds"] > 0


def test_a_model_that_names_another_claim_cant_reach_it(client, model, waiting):
    waiting("CLM-1001", "CLM-1003")
    model.scripts["CLM-1001"] = [
        call("get_claim", claim_id="CLM-1003"),
        *decide("decline")[1:],
    ]
    dispatcher.dispatch(2)
    assert claim(client, "CLM-1001")["decision"]["decision"] == "decline"
    assert claim(client, "CLM-1003")["decision"]["decision"] == "refer"
