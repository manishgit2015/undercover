"""The platform's settings: what they start as, who may change them, and what a
change does."""

import pytest

from backend.tests.sign_in import MARCUS, headers
from backend.tests.test_payout import calculate, line
from backend.tests.test_workflow import decide, held, start

FIRST = {
    "payout_approval_limit": 1000.0,
    "objectives": {"accuracy": 0.6, "grade": 1.0},
    "noise": {
        "accuracy": 0.1,
        "grade": 0.15,
        "cost_per_claim": 0.15,
        "seconds_per_claim": 0.15,
    },
    "tolerance": {
        "accuracy": 0.1,
        "grade": 0.15,
        "cost_per_claim": 1.0,
        "seconds_per_claim": 0.25,
    },
    "spending_limit": 0.5,
    "agents": 25,
}


def get(client):
    return client.get("/api/settings").json()


def change(client, **changes):
    return client.put("/api/settings", json=FIRST | changes)


def test_the_settings_start_as_our_teams_lab_had_them(client):
    settings = get(client)
    first = {"settings_id": 1, "changed_by": None, "changed_at": None}
    assert settings["current"] == FIRST | first
    assert settings["earlier"] == []
    assert [m["model"] for m in settings["models"]] == [
        "openai/gpt-6-luna",
        "google/gemini-3.5-flash-lite",
        "deepseek/deepseek-v4.1-flash",
    ]
    assert settings["models"][0] == {
        "model": "openai/gpt-6-luna",
        "reasoning_efforts": ["none", "low", "medium"],
        "input_price": 0.1,
        "output_price": 0.5,
    }


def test_a_change_records_who_made_it_and_when(client):
    changed = change(client, spending_limit=0.75).json()
    assert (changed["changed_by"], changed["spending_limit"]) == (
        "Dana Whitfield",
        0.75,
    )
    assert changed["changed_at"]
    settings = get(client)
    assert settings["current"] == changed
    assert [s["spending_limit"] for s in settings["earlier"]] == [0.5]


def test_a_new_approval_limit_applies_to_the_next_decision(client):
    before = held(client, "CLM-1002")
    start(client, "CLM-1001")
    assert not calculate(client, "passport", line(250, "expense")).json()[
        "needs_sign_off"
    ]
    change(client, payout_approval_limit=200)
    assert decide(client, "CLM-1001", "approve", 420).json()["status"] == (
        "waiting_for_sign_off"
    )
    assert calculate(client, "passport", line(250, "expense")).json()["needs_sign_off"]
    refusal = client.post("/api/claims/CLM-1001/payment", json={"amount": 420})
    assert refusal.json()["detail"] == (
        "The payout of $420.00 needs a handler's sign-off"
    )
    change(client, payout_approval_limit=5000)
    assert client.get("/api/claims/CLM-1002").json() == before
    refusal = client.post("/api/claims/CLM-1002/payment", json={"amount": 1350})
    assert refusal.json()["detail"] == (
        "The payout of $1,350.00 needs a handler's sign-off"
    )


def test_marcus_cant_change_a_setting(client):
    before = get(client)
    response = client.put("/api/settings", json=FIRST, headers=headers(MARCUS))
    assert response.status_code == 403
    assert response.json()["detail"].startswith("Marcus Oyelaran can't do this.")
    assert get(client) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"payout_approval_limit": -1},
        {"payout_approval_limit": None},
        {"objectives": {"accuracy": 1.01, "grade": 1}},
        {"objectives": {"accuracy": 0.6, "grade": 3.1}},
        {"objectives": {"accuracy": 0.6}},
        {"noise": FIRST["noise"] | {"cost_per_claim": -0.1}},
        {"tolerance": FIRST["tolerance"] | {"seconds_per_claim": 11}},
        {"spending_limit": -0.01},
        {"agents": 0},
        {"agents": 26},
    ],
)
def test_a_setting_out_of_range_is_refused(client, changes):
    before = get(client)
    assert change(client, **changes).status_code == 422
    assert get(client) == before
