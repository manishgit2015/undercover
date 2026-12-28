"""Every action a handler takes needs a valid sign-in from Supabase Auth."""

import time
from io import BytesIO
from urllib.request import OpenerDirector

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from backend import agent_service, auth
from backend.main import app
from backend.tests import sign_in
from backend.tests.sign_in import DANA, MARCUS, headers
from backend.tests.test_settings import FIRST
from backend.tests.test_settings import get as get_settings
from backend.tests.test_workflow import held

# The real one, which conftest.py replaces in every test.
fetch_data = auth.jwt.PyJWKClient.fetch_data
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
    "from the future": headers(DANA, iat=int(time.time()) + 600),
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
@pytest.mark.parametrize("bad", BAD_SIGN_INS)
def test_every_action_is_refused_without_a_valid_sign_in(
    client, asked, told, path, bad
):
    before = held(client, "CLM-1002"), get_settings(client)
    response = act(TestClient(app), path, BAD_SIGN_INS[bad])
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


@pytest.mark.parametrize(
    "answer",
    [
        b"<html>Down for maintenance</html>",
        b"",
        b"\xff\xfe",
        b"[]",
        b"{}",
        b'{"keys": []}',
        b'{"keys": [{"kty": "unknown"}]}',
    ],
)
def test_keys_that_cant_be_read_are_a_503(client, monkeypatch, answer):
    monkeypatch.setattr(auth.jwt.PyJWKClient, "fetch_data", fetch_data)
    monkeypatch.setattr(OpenerDirector, "open", lambda *_, **__: BytesIO(answer))
    response = client.get("/api/signed-in-handler")
    assert (response.status_code, response.json()["detail"]) == (503, auth.NO_KEYS)


class Reset(BytesIO):
    """An answer whose connection is reset while it's read."""

    def read(self, *_):
        raise ConnectionResetError("Reset by the other side")


def test_a_connection_reset_while_reading_the_keys_is_a_503(client, monkeypatch):
    monkeypatch.setattr(auth.jwt.PyJWKClient, "fetch_data", fetch_data)
    monkeypatch.setattr(OpenerDirector, "open", lambda *_, **__: Reset())
    response = client.get("/api/signed-in-handler")
    assert (response.status_code, response.json()["detail"]) == (503, auth.NO_KEYS)


@pytest.mark.parametrize("address", ["not an address", "ftp://x", "http://[::1"])
def test_an_address_that_isnt_one_is_a_503(client, monkeypatch, address):
    monkeypatch.setenv("VITE_SUPABASE_URL", address)
    monkeypatch.setattr(auth.jwt.PyJWKClient, "fetch_data", fetch_data)
    response = client.get("/api/signed-in-handler")
    assert (response.status_code, response.json()["detail"]) == (503, auth.NO_KEYS)


@pytest.mark.parametrize("error", [ValueError("Not JSON"), ConnectionResetError()])
def test_keys_that_cant_be_fetched_again_are_a_503(client, monkeypatch, error):
    """A token signed with a key the backend doesn't hold has it fetch them again."""
    assert client.get("/api/signed-in-handler").status_code == 200

    def broken(_):
        raise error

    monkeypatch.setattr(auth.jwt.PyJWKClient, "fetch_data", broken)
    monkeypatch.setattr(sign_in, "KEY_ID", "a-newer-key")
    response = client.get("/api/signed-in-handler", headers=headers(DANA))
    assert (response.status_code, response.json()["detail"]) == (503, auth.NO_KEYS)


@pytest.mark.parametrize("seconds", [1, 20])
def test_a_clock_a_little_slow_doesnt_refuse_a_sign_in(client, seconds):
    sent = headers(DANA, iat=int(time.time()) + seconds)
    assert client.get("/api/signed-in-handler", headers=sent).status_code == 200


@pytest.mark.parametrize("dates", [{"iat": 45}, {"exp": -45}])
def test_a_clock_further_out_refuses_a_sign_in(client, dates):
    sent = {name: int(time.time()) + seconds for name, seconds in dates.items()}
    refused = client.get("/api/signed-in-handler", headers=headers(DANA, **sent))
    assert refused.status_code == 401


def test_a_backend_without_a_project_says_so(client, monkeypatch):
    monkeypatch.delenv("VITE_SUPABASE_URL")
    response = client.get("/api/signed-in-handler")
    assert (response.status_code, response.json()["detail"]) == (503, auth.NOT_SET_UP)
