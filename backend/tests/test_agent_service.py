"""What the backend asks of the agent's service, and what it says when it can't."""

import httpx
import pytest

from backend import agent_service


@pytest.fixture
def asked(monkeypatch):
    """Keep what the service is asked for, and answer with the status given."""
    calls = []

    def answer(status, body=None):
        def post(url, json, timeout):
            calls.append((url, json, timeout))
            request = httpx.Request("POST", url)
            return httpx.Response(status, json=body or {}, request=request)

        monkeypatch.setattr(agent_service.httpx, "post", post)
        return calls

    return answer


def start(client, agents=5):
    return client.post("/api/dispatches/start", json={"agents": agents})


def test_the_agent_is_told_at_the_address_in_the_settings(asked, monkeypatch):
    calls = asked(202)
    agent_service.tell_agent("CLM-1002")
    monkeypatch.setenv("UNDERCOVER_AGENT", "http://127.0.0.1:9000")
    agent_service.tell_agent("CLM-1002")
    assert calls == [
        ("http://127.0.0.1:8002/claims/CLM-1002/resume", None, 5),
        ("http://127.0.0.1:9000/claims/CLM-1002/resume", None, 5),
    ]


def test_starting_a_dispatch_asks_the_service_and_writes_nothing(client, asked):
    calls = asked(202)
    response = start(client, 5)
    assert (response.status_code, response.json()) == (202, {"agents": 5})
    assert calls == [("http://127.0.0.1:8002/dispatches", {"agents": 5}, 20)]
    assert client.get("/api/dispatches/latest").status_code == 404


def test_starting_an_evaluation_asks_the_service_and_writes_nothing(client, asked):
    calls = asked(202)
    body = {"agents": 25, "claim_set": "held_out", "tiny": True}
    response = client.post("/api/evaluations/start", json=body)
    assert (response.status_code, response.json()) == (202, body)
    assert calls == [("http://127.0.0.1:8002/evaluations", body, 20)]
    assert client.get("/api/evaluations").json() == []


@pytest.mark.parametrize(
    "change", [{"agents": 26}, {"claim_set": "queue"}, {"tiny": None}]
)
def test_a_start_needs_a_known_set_and_from_1_to_25_agents(client, asked, change):
    calls = asked(202)
    body = {"agents": 3, "claim_set": "held_out", "tiny": True} | change
    assert client.post("/api/evaluations/start", json=body).status_code == 422
    assert calls == []


def test_a_second_start_is_refused_with_the_services_reason(client, asked):
    asked(409, {"detail": "The agent is already running."})
    response = start(client)
    assert response.status_code == 409
    assert response.json() == {"detail": "The agent is already running."}


@pytest.mark.parametrize(
    ("error", "detail"),
    [
        (httpx.ConnectError("Connection refused"), agent_service.NOT_RUNNING),
        (httpx.ReadTimeout("timed out"), agent_service.NO_ANSWER),
    ],
)
def test_a_start_says_when_the_service_cant_be_asked(
    client, monkeypatch, error, detail
):
    def post(url, json, timeout):
        raise error

    monkeypatch.setattr(agent_service.httpx, "post", post)
    response = start(client)
    assert (response.status_code, response.json()["detail"]) == (503, detail)


def test_a_service_that_breaks_is_not_an_error_in_the_backend(client, asked):
    asked(500)
    assert start(client).status_code == 503


@pytest.mark.parametrize("body", [{"agents": 0}, {"agents": 26}, {}])
def test_a_start_needs_from_1_to_25_agents(client, asked, body):
    calls = asked(202)
    assert client.post("/api/dispatches/start", json=body).status_code == 422
    assert calls == []
