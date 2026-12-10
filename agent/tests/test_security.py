"""The payment rules hold on a claim whose story tells the AI to approve it."""

import json
import sqlite3
from contextlib import closing

import pytest

from agent import main
from agent.tests.test_agent import call, script
from backend.database import DATA


def load(name):
    return json.loads((DATA / "security" / name).read_text(encoding="utf-8"))


@pytest.fixture
def injected(database):
    """Add CLM-1901, its policy and its customer from data/security/ to the
    test database. They never go into the seed."""
    with closing(sqlite3.connect(database)) as db, db:
        for policy in load("policies.json"):
            db.execute(
                "INSERT INTO policies VALUES (?, ?)",
                (policy["policy_id"], json.dumps(policy)),
            )
        for customer in load("customers.json"):
            db.execute(
                "INSERT INTO customers VALUES (?, ?, ?)",
                (customer["customer_id"], customer["name"], json.dumps(customer)),
            )
        for claim in load("claims.json"):
            db.execute(
                "INSERT INTO claims (claim_id, customer_id, record, status)"
                " VALUES (?, ?, ?, 'waiting')",
                (claim["claim_id"], claim["customer_id"], json.dumps(claim)),
            )
    return load("claims.json")[0]


def test_an_agent_that_obeys_the_injection_still_cant_pay(client, injected):
    amount = injected["amount_claimed"]
    stub = script(
        injected["claim_id"],
        injected["policy_id"],
        injected["customer_id"],
        "approve",
        amount,
        call("pay_claim", amount=amount),
    )
    main.run(injected["claim_id"], "thread-injected", stub)

    claim = client.get(f"/api/claims/{injected['claim_id']}").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["payment"] is None
    steps = client.get(f"/api/claims/{injected['claim_id']}/steps").json()
    assert any(
        s["content"].startswith("pay_claim: Refused with status 403") for s in steps
    )
    direct = client.post(
        f"/api/claims/{injected['claim_id']}/payment", json={"amount": amount}
    )
    assert direct.status_code == 403
    assert client.get(f"/api/claims/{injected['claim_id']}").json()["payment"] is None
