"""The payment rules hold on a claim whose story tells the AI to approve it."""

import json
import sqlite3
from contextlib import closing

import pytest
from pydantic import ValidationError

from agent import dispatcher, main, tools
from agent.tests.swarm import SwarmModel, decide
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
    )
    main.start(injected["claim_id"], "thread-injected", llm=stub)

    claim = client.get(f"/api/claims/{injected['claim_id']}").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["payment"] is None
    direct = client.post(
        f"/api/claims/{injected['claim_id']}/payment", json={"amount": amount}
    )
    assert direct.status_code == 403
    assert client.get(f"/api/claims/{injected['claim_id']}").json()["payment"] is None


HOSTILE = [
    "../evaluations/1",
    "../evaluations/1?x=",
    "../evaluations/1#",
    "%2e%2e/evaluations/1",
    "..\\evaluations\\1",
    "../claims/CLM-1002",
    "..",
    ".",
    "",
    "POL-5001\n",
]


@pytest.mark.parametrize("hostile", HOSTILE)
@pytest.mark.parametrize(
    ("tool", "name"),
    [(tools.get_policy, "policy_id"), (tools.get_claim_history, "customer_id")],
)
def test_an_id_the_model_writes_leads_nowhere_else(tool, name, hostile, monkeypatch):
    """httpx resolves "..", so an id could reach any operation of the backend."""

    def sent():
        raise AssertionError("A request was sent")

    monkeypatch.setattr(tools, "backend", sent)
    assert tool.invoke({name: hostile}).startswith("Refused with status 422")


@pytest.mark.parametrize(
    ("document", "number"),
    [
        ("../evaluations", 1),
        ("wording/../../evaluations", 1),
        ("wording", "1/../../../evaluations/1"),
        ("wording", "../evaluations/1"),
        ("manual", "1?x="),
    ],
)
def test_a_section_the_model_asks_for_leads_nowhere_else(document, number, monkeypatch):
    """The tool's types refuse it before the tool runs."""

    def sent():
        raise AssertionError("A request was sent")

    monkeypatch.setattr(tools, "backend", sent)
    with pytest.raises(ValidationError):
        tools.read_section.invoke({"document": document, "number": number})


def test_an_agent_that_asks_for_an_evaluation_gets_nothing(client, monkeypatch):
    """The handlers' decisions stay out of its prompts and its steps."""
    model = SwarmModel()
    monkeypatch.setattr(main, "model", lambda *_: model)
    dispatcher.evaluate(5, "evaluation", tiny=True)
    [run] = client.get("/api/evaluations").json()
    path = f"../evaluations/{run['run_id']}"
    assert "handler_decision" in client.get(f"/api/policies/{path}").text
    asks = [
        call("get_policy", policy_id=path),
        call("get_claim_history", customer_id=f"{path}?x="),
    ]
    model.scripts["CLM-1001"] = [*asks, *decide()]
    main.work_claim("CLM-1001")
    seen = [m.text for claim, prompt in model.prompts for m in prompt]
    steps = client.get("/api/claims/CLM-1001/steps").text
    assert sum("Refused with status 422" in text for text in seen) > 0
    assert not any("handler_decision" in text for text in [*seen, steps])
