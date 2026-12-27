"""Values that no claim could hold are refused with 422, never a 500. They're sent
as raw JSON, because a client wouldn't write most of them."""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.test_workflow import start

HUGE = "1" + "0" * 400
LONG = "1" + "0" * 30
# The JSON for a NUL character, and for half of a pair that makes one character.
NUL, HALF = '"a\\u0000b"', '"a\\ud800b"'


@pytest.fixture
def raw(client):
    """Send a body written by hand, with server errors returned as 500s."""
    start(client, "CLM-1001")
    server = TestClient(app, raise_server_exceptions=False)

    def send(path, fields):
        body = ", ".join(f'"{name}": {value}' for name, value in fields.items())
        headers = {"content-type": "application/json"}
        return server.post(f"/api{path}", content=f"{{{body}}}", headers=headers)

    return send


def covered(**changes):
    """A payout request for one line, with some of the line's values changed."""
    line = {
        "description": '"A line"',
        "amount": "100",
        "quantity": "1",
        "kind": '"item"',
        "nights": "0",
        "hours": "0",
    }
    line = ", ".join(f'"{name}": {v}' for name, v in (line | changes).items())
    return {"benefit": '"baggage"', "lines": f"[{{{line}}}]", "paid_by_others": "0"}


def decision(**changes):
    good = {"decision": '"approve"', "payout": "420", "section": '"S"', "reason": '"R"'}
    return good | changes


def dispatch(**changes):
    return {"agents": "3", "model": '"m"', "reasoning_effort": '"low"'} | changes


def spent(**changes):
    good = {"input_tokens": "1", "output_tokens": "1", "cost": "1", "seconds": "1"}
    return good | changes


CLAIM = "/claims/CLM-1001"


@pytest.mark.parametrize(
    ("path", "fields"),
    [
        (f"{CLAIM}/payout", covered(quantity=HUGE)),
        (f"{CLAIM}/payout", covered(kind='"hotel"', nights=HUGE)),
        (f"{CLAIM}/payout", covered(kind='"meals_without_receipts"', hours="1e999")),
        (f"{CLAIM}/payout", covered(amount="NaN")),
        (f"{CLAIM}/payout", covered(amount="1e999")),
        (f"{CLAIM}/payout", covered() | {"paid_by_others": "Infinity"}),
        (f"{CLAIM}/decision", decision(payout="1e999")),
        (f"{CLAIM}/decision", decision(payout="NaN")),
        (f"{CLAIM}/decision", decision(payout="0.004")),
        (f"{CLAIM}/decision", decision(reason=NUL)),
        (f"{CLAIM}/decision", decision(section=HALF)),
        (f"{CLAIM}/payment", {"amount": "NaN"}),
        ("/claims/CLM-1003/start", {"thread_id": NUL}),
        (f"{CLAIM}/steps", {"kind": '"message"', "content": NUL}),
        (f"{CLAIM}/fail", {"reason": HALF}),
        (f"{CLAIM}/sign-off", {"handler_id": NUL}),
        ("/dispatches", dispatch(agents=LONG)),
        ("/dispatches", dispatch(model=NUL)),
        ("/dispatches", dispatch(reasoning_effort=HALF)),
        (f"/runs/{LONG}/finish", {}),
        ("/evaluations", dispatch(claim_set='"other"', tiny="true")),
        ("/evaluations", dispatch(claim_set='"held_out"', tiny="null")),
        ("/evaluations", dispatch(claim_set='"held_out"', tiny="true", model=NUL)),
        ("/runs/3000000000/claims", {"claim_ids": "[]"}),
        ("/runs/1/claims", {"claim_ids": f"[{NUL}]"}),
        ("/runs/-3000000000/finish", {}),
        ("/claims/CLM%00/start", {"thread_id": '"t"'}),
        (f"{CLAIM}/work", {"run_id": "3000000000"}),
        ("/work/1/model-calls", spent(cost="NaN")),
        ("/work/1/model-calls", spent(cost="1e999")),
        ("/work/1/model-calls", spent(input_tokens=HUGE)),
        ("/work/1/model-calls", spent(seconds="Infinity")),
        (f"/work/{LONG}/finish", {"seconds": "1"}),
        ("/work/1/finish", {"seconds": "1e999"}),
    ],
)
def test_a_value_out_of_range_is_refused(client, raw, path, fields):
    before = client.get("/api/claims").json()
    response = raw(path, fields)
    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"]
    assert client.get("/api/claims").json() == before
    assert client.get("/api/claims/CLM-1001/steps").json() == []


@pytest.mark.parametrize(
    "path",
    [
        "/claims/CLM%00",
        "/claims/CLM%00/steps",
        "/policies/POL%00",
        "/customers/CUS%00/claims",
    ],
)
def test_an_id_with_a_nul_character_is_refused(client, path):
    assert client.get(f"/api{path}").status_code == 422
