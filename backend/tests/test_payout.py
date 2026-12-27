"""The payout rules, against amounts worked out by hand from the wording and the
manual. CLM-1001 is on Premium; each test gives it the policy it needs."""

import json
import sqlite3
from contextlib import closing

import pytest

from backend import database as store
from backend import seed


@pytest.fixture
def policy(database):
    """Change the policy of CLM-1001."""

    def change(plan, add_ons=(), travelers=1, trip_cost=3100.0):
        with closing(sqlite3.connect(database)) as db, db:
            row = db.execute("SELECT record FROM policies WHERE policy_id = 'POL-2001'")
            record = json.loads(row.fetchone()[0])
            record["plan"] = plan
            record["add_ons"] = list(add_ons)
            record["travelers"] = [f"Traveler {n}" for n in range(travelers)]
            record["trip"]["trip_cost"] = trip_cost
            db.execute(
                "UPDATE policies SET record = ? WHERE policy_id = 'POL-2001'",
                (json.dumps(record),),
            )

    return change


def line(amount, kind="item", quantity=1, nights=0, hours=0.0):
    return {
        "description": f"A {kind}",
        "amount": amount,
        "quantity": quantity,
        "kind": kind,
        "nights": nights,
        "hours": hours,
    }


def calculate(client, benefit, *lines, paid_by_others=0.0, claim_id="CLM-1001"):
    return client.post(
        f"/api/claims/{claim_id}/payout",
        json={
            "benefit": benefit,
            "lines": list(lines),
            "paid_by_others": paid_by_others,
        },
    )


@pytest.mark.parametrize(
    ("terms", "claimed", "payout"),
    [
        # The manual's worked examples, in section 6.
        (("economy",), ("baggage", [line(220), line(140), line(25)], 0), 215),
        (("first",), ("trip_delay", [line(1720, "expense")], 0), 1500),
        (
            ("premium", ["electronics_plus"]),
            ("baggage", [line(1450, "electronics")], 0),
            1150,
        ),
        # Without Electronics Plus, the laptop counts at Premium's $300.
        (("premium",), ("baggage", [line(1450, "electronics")], 0), 250),
        # Three shirts have three limits, and a set has one.
        (("economy",), ("baggage", [line(360, quantity=3)], 0), 260),
        (("economy",), ("baggage", [line(360)], 0), 50),
        # $100 of cash in all, less the deductible of $50.
        (("premium",), ("baggage", [line(80, "cash"), line(90, "cash")], 0), 50),
        # Two nights at $350 for one room, then for the two rooms three need.
        (("first",), ("trip_delay", [line(900, "hotel", nights=2)], 0), 700),
        (("first", [], 3), ("trip_delay", [line(1450, "hotel", nights=2)], 0), 1400),
        # 11 hours is one day at $35, and 30 hours is two for each traveler.
        (
            ("premium",),
            ("trip_delay", [line(80, "meals_without_receipts", hours=11)], 0),
            35,
        ),
        (
            ("premium", [], 2),
            ("trip_delay", [line(200, "meals_without_receipts", hours=30)], 0),
            140,
        ),
        # What others paid comes off before the deductible.
        (("premium",), ("baggage", [line(250)], 120), 80),
        # The deductible applies to medical, and not to a passport.
        (("premium",), ("emergency_medical", [line(3800, "expense")], 0), 3750),
        (("premium",), ("passport", [line(200, "expense")], 0), 200),
        # The maximum of the benefit, and of the trip cost when that's lower.
        (("economy",), ("baggage_delay", [line(140, "expense")], 0), 100),
        (("premium",), ("trip_cancellation", [line(4000, "expense")], 0), 3100),
        (("economy",), ("trip_interruption", [line(4000, "expense")], 0), 1500),
        # Nothing is left once the airline and the deductible come off.
        (("premium",), ("baggage", [line(200)], 300), 0),
        (("premium",), ("baggage", [line(30)], 0), 0),
    ],
)
def test_payouts(client, policy, terms, claimed, payout):
    policy(*terms)
    benefit, lines, paid_by_others = claimed
    result = calculate(client, benefit, *lines, paid_by_others=paid_by_others).json()
    assert result["payout"] == payout
    assert result["needs_sign_off"] == (payout > 1000)
    steps = sum(step["amount"] for step in result["calculation"])
    assert round(steps, 2) == payout


def test_the_calculation_shows_each_step(client, policy):
    """The lab's example: an Economy policy, where the airline has paid $100."""
    policy("economy")
    result = calculate(
        client,
        "baggage",
        line(239.99) | {"description": "Hard-shell suitcase"},
        line(74.97, quantity=3) | {"description": "Three T-shirts"},
        paid_by_others=100,
    ).json()
    assert result == {
        "calculation": [
            {"step": "Hard-shell suitcase, limited to $150.00", "amount": 150.0},
            {"step": "Three T-shirts", "amount": 74.97},
            {"step": "Less what others have paid or refunded", "amount": -100.0},
            {"step": "Less the deductible", "amount": -100.0},
        ],
        "payout": 24.97,
        "needs_sign_off": False,
    }


def test_the_sign_off_limit_comes_from_the_company_settings(
    client, database, monkeypatch
):
    original = store.load

    def load(name):
        data = original(name)
        return data | {"payout_approval_limit": 200.0} if "company" in name else data

    assert not calculate(client, "passport", line(250, "expense")).json()[
        "needs_sign_off"
    ]
    monkeypatch.setattr(seed, "load", load)
    seed.seed(store.open_sqlite(database))
    assert calculate(client, "passport", line(250, "expense")).json()["needs_sign_off"]


def test_a_calculation_changes_nothing(client):
    before = client.get("/api/claims/CLM-1001").json()
    assert calculate(client, "trip_delay", line(420, "expense")).status_code == 200
    assert client.get("/api/claims/CLM-1001").json() == before


def test_a_calculation_needs_a_known_claim_and_valid_lines(client):
    good = line(420, "expense")
    unknown = calculate(client, "trip_delay", good, claim_id="CLM-9999")
    assert unknown.status_code == 404
    assert calculate(client, "lost_luggage", good).status_code == 422
    assert calculate(client, "trip_delay").status_code == 422
    assert calculate(client, "trip_delay", line(-1)).status_code == 422
    assert calculate(client, "trip_delay", good, paid_by_others=-1).status_code == 422
    assert calculate(client, "trip_delay", line(1, "jewels")).status_code == 422


@pytest.mark.parametrize(
    ("kind", "needs"),
    [
        ("hotel", "A hotel needs its number of nights"),
        ("meals_without_receipts", "Meals without receipts need the delay's hours"),
    ],
)
def test_a_line_paid_by_time_needs_its_length(client, kind, needs):
    """With none, its limit would be $0, and a covered line would pay nothing."""
    response = calculate(client, "trip_delay", line(500, kind))
    assert response.status_code == 422
    assert needs in response.json()["detail"][0]["msg"]
