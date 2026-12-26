"""A handler's sign-off picks the claim back up, in the agent's service. The backend
calls the service as it does when both run, but through a test client."""

import httpx
import pytest
from fastapi.testclient import TestClient

import backend.main
from agent import checkpoints, main, service, tools
from agent.tests.test_claim import decide, stub

LINE = "CLM-1002  approve  $1,350.00  paid"


@pytest.fixture
def model(monkeypatch):
    """The model of a claim that a handler signs off. It has nothing more to say."""
    model = stub(*decide("approve", 1350.0))
    monkeypatch.setattr(main, "model", lambda: model)
    return model


@pytest.fixture
def agent():
    """The agent's service, running."""
    with TestClient(service.app) as running:
        wait()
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


def claim(client):
    return client.get("/api/claims/CLM-1002").json()


def sign_off(client):
    body = {"handler_id": "HND-01"}
    response = client.post("/api/claims/CLM-1002/sign-off", json=body)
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

    def unfinished():
        done.append("backend up")
        return []

    monkeypatch.setattr(service, "unfinished", unfinished)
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

    def unfinished():
        calls.append(1)
        if len(calls) <= refusals:
            raise httpx.ConnectError("Connection refused")
        return []

    monkeypatch.setattr(service, "unfinished", unfinished)
    monkeypatch.setattr(service, "BACKEND_TRIES", 3)
    monkeypatch.setattr(service, "RETRY_SECONDS", 0)
    service.pick_up()
    assert len(calls) == 3
    assert ("can't be reached" not in caplog.text) == picked_up
