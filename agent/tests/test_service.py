"""A handler's sign-off picks the claim back up, in the agent's service. The backend
calls the service as it does when both run, but through a test client."""

import io
import socket
import sys
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

import backend.main
from agent import __main__ as cli
from agent import checkpoints, lock, main, service, tools
from agent.tests.test_claim import decide, stub

LINE = "CLM-1002  approve  $1,350.00  paid"


@pytest.fixture
def model(monkeypatch):
    """The model of a claim that a handler signs off. It has nothing more to say."""
    model = stub(*decide("approve", 1350.0))
    monkeypatch.setattr(main, "model", lambda *_: model)
    return model


@pytest.fixture(autouse=True)
def exits(monkeypatch):
    """Keep the service from ending the tests with it when it's stopped."""
    codes = []
    monkeypatch.setattr(service.os, "_exit", codes.append)
    return codes


@pytest.fixture
def agent():
    """The agent's service, running."""
    with TestClient(service.app) as running:
        wait()
        finish_runs()
        yield running


@pytest.fixture
def connected(agent, monkeypatch):
    """The backend tells the service about each sign-off."""

    def tell(claim_id):
        assert agent.post(f"/claims/{claim_id}/resume").status_code == 202

    monkeypatch.setattr(backend.main, "tell_agent", tell)


def wait():
    """Wait until the service has done the work it was given."""
    service.worker.submit(lambda: None).result(timeout=30)


def create_dispatch(client):
    assert client.post("/api/dispatches", json={"agents": 3}).status_code == 200


def finish_runs():
    """Wait until the service has ended the run it was given."""
    service.runner.submit(lambda: None).result(timeout=30)


def claim(client):
    return client.get("/api/claims/CLM-1002").json()


def sign_off(client):
    response = client.post("/api/claims/CLM-1002/sign-off")
    assert response.status_code == 200
    return response.json()


def payments(client):
    """The payments the graph recorded among the claim's steps."""
    steps = client.get("/api/claims/CLM-1002/steps").json()
    return [s["content"] for s in steps if s["content"].startswith("Paid")]


def test_the_service_is_healthy(agent):
    assert agent.get("/health").json() == {"status": "ok"}


@pytest.mark.usefixtures("connected")
def test_a_sign_off_pays_the_claim_without_the_model(client, model):
    assert main.work_claim("CLM-1002").endswith("waiting for sign-off")
    paused, prompts = claim(client), len(model.prompts)
    assert paused["payment"] is None

    signed = sign_off(client)
    wait()
    done = claim(client)
    assert (done["status"], done["thread_id"]) == ("decided", paused["thread_id"])
    assert done["payment"]["amount"] == 1350.0
    assert done["payment"]["signed_off_by"] == "Dana Whitfield"
    assert done["payment"]["signed_off_at"] == signed["sign_off"]["signed_off_at"]
    assert payments(client) == ["Paid $1,350.00."]
    assert len(model.prompts) == prompts


@pytest.mark.usefixtures("connected", "model")
def test_a_sign_off_before_the_pause_ends_in_one_payment(client, monkeypatch):
    """The handler signs off as the decision is recorded, before the graph saves
    it, so the service and the first agent both finish the claim."""
    original = tools.request

    def request(method, url, body=None):
        response = original(method, url, body)
        if url.endswith("/decision"):
            monkeypatch.setattr(tools, "request", original)
            sign_off(client)
            wait()
        return response

    monkeypatch.setattr(tools, "request", request)
    assert main.work_claim("CLM-1002") == LINE
    assert claim(client)["payment"]["amount"] == 1350.0


@pytest.mark.usefixtures("model")
def test_a_sign_off_while_the_service_is_down_is_paid_when_it_starts(client):
    main.work_claim("CLM-1002")
    assert sign_off(client)["status"] == "in_progress"
    with TestClient(service.app):
        wait()
        wait()  # the first wait can come before the claim it picks up is queued
    assert claim(client)["payment"]["amount"] == 1350.0


@pytest.mark.usefixtures("model")
def test_a_sign_off_while_the_service_is_down_is_paid_by_the_next_run(client):
    main.work_claim("CLM-1002")
    sign_off(client)
    assert main.work_claim("CLM-1002") == LINE
    assert payments(client) == ["Paid $1,350.00."]


@pytest.mark.usefixtures("model")
def test_a_signed_off_claim_with_no_saved_progress_is_paid(client, saved, monkeypatch):
    main.work_claim("CLM-1002")
    monkeypatch.setattr(checkpoints, "memory", type(checkpoints.memory)())
    sign_off(client)
    assert main.work_claim("CLM-1002") == LINE


@pytest.mark.usefixtures("model")
def test_the_service_leaves_a_claim_that_isnt_signed_off(client, agent):
    main.work_claim("CLM-1002")
    before = claim(client)
    assert agent.post("/claims/CLM-1002/resume").status_code == 202
    wait()
    assert claim(client) == before
    assert before["status"] == "waiting_for_sign_off"


@pytest.mark.usefixtures("model")
def test_telling_the_service_twice_pays_once(client, agent):
    main.work_claim("CLM-1002")
    sign_off(client)
    agent.post("/claims/CLM-1002/resume")
    agent.post("/claims/CLM-1002/resume")
    wait()
    assert payments(client) == ["Paid $1,350.00."]


def test_the_service_logs_a_failure_and_carries_on(agent, caplog):
    agent.post("/claims/CLM-9999/resume")
    wait()
    assert "resume CLM-9999 failed" in caplog.text
    assert agent.get("/health").status_code == 200


def test_the_service_connects_once_the_backend_has_made_the_schema(monkeypatch):
    """Progress is saved in a schema that the backend makes when it starts."""
    done = []

    def answer(method, path):
        if path == "/api/health":
            done.append("backend up")
        return []

    monkeypatch.setattr(service, "stop_old_runs", lambda: None)
    monkeypatch.setattr(service, "call_backend", answer)
    monkeypatch.setattr(service, "checkpointer", lambda: done.append("connected"))
    with TestClient(service.app):
        wait()
        wait()  # as above
    assert done == ["backend up", "connected"]


@pytest.mark.parametrize(("refusals", "picked_up"), [(2, True), (3, False)])
def test_the_service_waits_for_the_backend_to_start(
    monkeypatch, caplog, refusals, picked_up
):
    calls = []

    def answer(method, path):
        calls.append(path)
        if len(calls) <= refusals:
            raise httpx.ConnectError("Connection refused")
        return []

    monkeypatch.setattr(service, "call_backend", answer)
    monkeypatch.setattr(service, "BACKEND_TRIES", 3)
    monkeypatch.setattr(service, "RETRY_SECONDS", 0)
    service.pick_up()
    assert calls.count("/api/health") == 3
    assert ("/api/unfinished-claims" in calls) == picked_up
    assert ("can't be reached" not in caplog.text) == picked_up


def test_a_dispatch_runs_in_the_background(client, agent, model, monkeypatch):
    dispatched = []
    monkeypatch.setattr(service, "dispatch", lambda *args: dispatched.append(args))
    response = agent.post("/dispatches", json={"agents": 5})
    assert (response.status_code, response.json()) == (202, {"agents": 5})
    finish_runs()
    assert dispatched == [(5, service.resuming)]


@pytest.mark.parametrize("agents", [0, 26, None])
def test_a_dispatch_needs_from_1_to_25_agents(agent, agents):
    assert agent.post("/dispatches", json={"agents": agents}).status_code == 422


@pytest.fixture
def real_lock(monkeypatch):
    """A lock on a port that nothing else uses, which only one can hold."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    monkeypatch.setattr(lock, "LOCK_PORT", port)


@pytest.mark.usefixtures("connected", "real_lock")
def test_a_sign_off_is_paid_while_a_dispatch_runs(client, agent, model, monkeypatch):
    """The dispatch is going for the whole test, so a second one is refused, and a
    handler doesn't have to wait for it."""
    main.work_claim("CLM-1002")
    going, over = threading.Event(), threading.Event()

    def dispatch(agents, resuming):
        create_dispatch(client)
        going.set()
        over.wait(30)
        raise RuntimeError("The dispatch broke")

    monkeypatch.setattr(service, "dispatch", dispatch)
    agent.post("/dispatches", json={"agents": 3})
    assert going.wait(30)
    second = agent.post("/dispatches", json={"agents": 3})
    assert (second.status_code, second.json()["detail"]) == (
        409,
        "A dispatch is running. Wait for it to finish.",
    )
    sign_off(client)
    wait()
    assert claim(client)["payment"]["amount"] == 1350.0
    over.set()
    finish_runs()
    # A dispatch that broke is marked as stopped, and doesn't hold up the next one.
    assert client.get("/api/dispatches/latest").json()["status"] == "stopped"
    assert agent.post("/dispatches", json={"agents": 3}).status_code == 202
    finish_runs()


def test_a_dispatch_is_told_which_claims_are_being_paid(client, model, monkeypatch):
    main.work_claim("CLM-1002")
    sign_off(client)
    seen = []
    original = service.work_claim

    def work_claim(claim_id):
        seen.append(set(service.resuming))
        return original(claim_id)

    monkeypatch.setattr(service, "work_claim", work_claim)
    service.pay("CLM-1002")
    wait()
    assert (seen, service.resuming) == ([{"CLM-1002"}], set())


def test_a_run_that_ended_with_the_last_service_is_stopped_first(
    client, model, monkeypatch
):
    """Even a dispatch that's asked for at once waits for that."""
    create_dispatch(client)
    seen = []

    def dispatch(agents, resuming):
        seen.append(client.get("/api/dispatches/latest").json()["status"])

    monkeypatch.setattr(service, "dispatch", dispatch)
    with TestClient(service.app) as running:
        assert running.post("/dispatches", json={"agents": 3}).status_code == 202
        finish_runs()
    assert seen == ["stopped"]


def test_the_service_ends_at_once_when_its_stopped(model, exits):
    with TestClient(service.app):
        assert exits == []
    assert exits == [0]


@pytest.mark.usefixtures("real_lock")
def test_the_service_and_the_command_share_a_lock(agent, monkeypatch, capsys):
    """Each is refused while the other works, so no claim is worked by both."""
    going, over = threading.Event(), threading.Event()

    def work(*args):
        going.set()
        over.wait(30)

    monkeypatch.setattr(service, "dispatch", work)
    monkeypatch.setattr(cli, "work_claim", work)
    with lock.take():
        refused = agent.post("/dispatches", json={"agents": 3})
    assert refused.status_code == 409
    assert refused.json()["detail"].startswith(service.ALREADY_RUNNING)
    agent.post("/dispatches", json={"agents": 3})
    assert going.wait(30)
    with pytest.raises(SystemExit) as refused:
        cli.main(["CLM-1001"])
    assert (refused.value.code, capsys.readouterr().err) == (1, f"{cli.RUNNING}\n")
    over.set()
    finish_runs()


def test_a_dispatch_prints_any_character(client, model, monkeypatch):
    """`npm run dev` gives the service a pipe, which is cp1252 on Windows."""
    piped = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(piped, "cp1252"))

    def fails(claim_id):
        raise RuntimeError("\u8bf7\u6c42\u8fc7\u591a")

    monkeypatch.setattr(main, "first_state", fails)
    with TestClient(service.app) as running:
        wait()
        finish_runs()
        assert running.post("/dispatches", json={"agents": 3}).status_code == 202
        finish_runs()
        sys.stdout.flush()
    assert "\u8bf7\u6c42\u8fc7\u591a" in piped.getvalue().decode("utf-8")
    assert client.get("/api/dispatches/latest").json()["status"] == "finished"
