"""Every action a handler takes needs a valid sign-in from Supabase Auth."""

import time

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from backend import agent_service, auth
from backend.main import app
from backend.tests.sign_in import DANA, MARCUS, headers
from backend.tests.test_settings import FIRST
from backend.tests.test_settings import get as get_settings
from backend.tests.test_workflow import held

EVALUATION = {"agents": 3, "claim_set": "held_out", "tiny": True}
# Each action a handler takes, with a body it would be allowed with.
ACTIONS = {
    "/api/claims/CLM-1002/sign-off": None,
    "/api/dispatches/start": {"agents": 3},
    "/api/evaluations/start": EVALUATION,
    "/api/settings": FIRST | {"spending_limit": 9},
    "/api/rounds/start": None,
    "/api/rounds/1/stop": None,
    "/api/proposals/1/decide": {"approved": False, "reason": "Too long"},
}
# The ones that aren't sent with POST.
METHODS = {"/api/settings": "PUT"}
BAD_SIGN_INS = {
    "none": {},
    "not a token": {"Authorization": "Bearer nonsense"},
    "another scheme": {"Authorization": "Basic ZGFuYTpwYXNz"},
    "expired": headers(DANA, exp=int(time.time()) - 60),
    "no expiry": headers(DANA, exp=None),
    "another key": headers(DANA, key=ec.generate_private_key(ec.SECP256R1())),
    "a shared secret": headers(DANA, key="s" * 32, algorithm="HS256"),
    "another audience": headers(DANA, aud="anon"),
    "another project": headers(DANA, iss="https://other.supabase.test/auth/v1"),
    "no email": headers(""),
}


@pytest.fixture
def asked(monkeypatch):
    """What the agent's service is asked for."""
    calls = []
    monkeypatch.setattr(agent_service, "start", lambda *args: calls.append(args))
    return calls


def act(client, path, sent):
    """Ask for one of the actions, with these headers."""
    method = METHODS.get(path, "POST")
    return client.request(method, path, json=ACTIONS[path], headers=sent)


@pytest.mark.parametrize("path", ACTIONS)
@pytest.mark.parametrize("sign_in", BAD_SIGN_INS)
def test_every_action_is_refused_without_a_valid_sign_in(
    client, asked, told, path, sign_in
):
    before = held(client, "CLM-1002"), get_settings(client)
    response = act(TestClient(app), path, BAD_SIGN_INS[sign_in])
    assert (response.status_code, response.json()["detail"]) == (401, auth.SIGN_IN)
    claim = client.get("/api/claims/CLM-1002").json()
    assert (claim, get_settings(client)) == before
    assert (asked, told) == ([], [])


@pytest.mark.parametrize("path", ACTIONS)
def test_someone_who_isnt_a_handler_is_refused(client, asked, path):
    response = act(client, path, headers("visitor@undercover.example"))
    assert (response.status_code, response.json()["detail"]) == (
        403,
        auth.NOT_A_HANDLER,
    )
    assert asked == []


def test_the_signed_in_handler_has_no_email_address(client):
    response = client.get("/api/signed-in-handler")
    assert response.json() == {
        "handler_id": "HND-01",
        "name": "Dana Whitfield",
        "role": "Senior Claims Handler",
        "can_approve_over_limit": True,
    }


def test_marcus_cant_sign_off_over_the_limit(client):
    sent = headers(MARCUS.upper())
    handler = client.get("/api/signed-in-handler", headers=sent).json()
    assert (handler["name"], handler["can_approve_over_limit"]) == (
        "Marcus Oyelaran",
        False,
    )


def test_no_operation_returns_an_email_address(client):
    models = client.get("/openapi.json").json()["components"]["schemas"]
    assert not [
        name for name, m in models.items() if "email" in m.get("properties", {})
    ]


def test_keys_that_cant_be_fetched_are_a_503(client, monkeypatch):
    def fetch(_):
        raise auth.jwt.PyJWKClientConnectionError("Connection refused")

    monkeypatch.setattr(auth.jwt.PyJWKClient, "fetch_data", fetch)
    response = client.get("/api/signed-in-handler")
    assert (response.status_code, response.json()["detail"]) == (503, auth.NO_KEYS)


def test_a_backend_without_a_project_says_so(client, monkeypatch):
    monkeypatch.delenv("VITE_SUPABASE_URL")
    response = client.get("/api/signed-in-handler")
    assert (response.status_code, response.json()["detail"]) == (503, auth.NOT_SET_UP)
