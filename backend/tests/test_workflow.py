import sqlite3
from contextlib import closing

import httpx
import pytest

from backend import main
from backend.main import tell_agent


def start(client, claim_id):
    return client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "t-1"})


def decide(client, claim_id, decision, payout):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "section": "Section 3, Trip Delay",
            "reason": "The delay was covered.",
        },
    )


def pay(client, claim_id, amount):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client, claim_id, handler_id):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def give_back(client, claim_id):
    return client.post(f"/api/claims/{claim_id}/return")


def fail(client, claim_id, reason="Timed out"):
    return client.post(f"/api/claims/{claim_id}/fail", json={"reason": reason})


def left(client, claim_id):
    for _ in range(2):
        start(client, claim_id)
        fail(client, claim_id)


def test_a_failed_claim_goes_back_to_the_queue_with_its_steps(client):
    start(client, "CLM-1001")
    client.post("/api/claims/CLM-1001/steps", json={"kind": "message", "content": "Hi"})
    claim = fail(client, "CLM-1001", "The model timed out").json()
    assert (claim["status"], claim["failures"], claim["failure"]) == (
        "waiting",
        1,
        "The model timed out",
    )
    assert claim["thread_id"] is None
    late = client.post(
        "/api/claims/CLM-1001/steps", json={"kind": "message", "content": "Late"}
    )
    assert late.status_code == 409
    assert len(client.get("/api/claims/CLM-1001/steps").json()) == 1
    assert start(client, "CLM-1001").status_code == 200


def test_a_claim_that_fails_twice_is_left_for_a_handler(client):
    left(client, "CLM-1001")
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["failures"]) == ("left_for_handler", 2)
    queue = {c["claim_id"]: c["status"] for c in client.get("/api/claims").json()}
    assert queue["CLM-1001"] == "left_for_handler"


def test_a_failure_needs_a_reason_and_a_known_claim(client):
    start(client, "CLM-1001")
    assert fail(client, "CLM-1001", "").status_code == 422
    assert fail(client, "CLM-9999").status_code == 404


def test_a_stuck_claim_returns_to_the_queue_with_its_steps(client):
    start(client, "CLM-1001")
    client.post("/api/claims/CLM-1001/steps", json={"kind": "message", "content": "Hi"})
    response = give_back(client, "CLM-1001")
    assert response.status_code == 200
    assert response.json()["status"] == "waiting"
    assert response.json()["thread_id"] is None
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [(s["kind"], s["content"], s["thread_id"]) for s in steps] == [
        ("message", "Hi", "t-1")
    ]
    assert (
        client.post(
            "/api/claims/CLM-1001/steps", json={"kind": "message", "content": "Late"}
        ).status_code
        == 409
    )
    assert start(client, "CLM-1001").status_code == 200
    assert give_back(client, "CLM-9999").status_code == 404


def test_start_claim(client):
    response = start(client, "CLM-1001")
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"
    assert response.json()["thread_id"] == "t-1"
    assert start(client, "CLM-1001").status_code == 409


def test_start_needs_a_thread_id(client):
    response = client.post("/api/claims/CLM-1001/start", json={"thread_id": ""})
    assert response.status_code == 422


def test_steps(client):
    assert (
        client.post(
            "/api/claims/CLM-1001/steps", json={"kind": "message", "content": "Hi"}
        ).status_code
        == 409
    )
    start(client, "CLM-1001")
    for kind, content in (("tool_call", "get_claim"), ("tool_result", "{}")):
        response = client.post(
            "/api/claims/CLM-1001/steps", json={"kind": kind, "content": content}
        )
        assert response.status_code == 200
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [(s["kind"], s["content"]) for s in steps] == [
        ("tool_call", "get_claim"),
        ("tool_result", "{}"),
    ]
    assert steps[0]["step_id"] < steps[1]["step_id"]
    assert all(s["thread_id"] == "t-1" and s["created_at"] for s in steps)
    assert client.get("/api/claims/CLM-1002/steps").json() == []
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404


def test_step_kind_must_be_known(client):
    start(client, "CLM-1001")
    response = client.post(
        "/api/claims/CLM-1001/steps", json={"kind": "thought", "content": "Hmm"}
    )
    assert response.status_code == 422


def test_decision_needs_a_claim_in_progress(client):
    assert decide(client, "CLM-1001", "decline", 0).status_code == 409
    assert decide(client, "CLM-9999", "decline", 0).status_code == 404


@pytest.mark.parametrize(
    ("decision", "payout", "section"),
    [
        ("approve", 0, "Section 3"),
        ("decline", 50, "Section 3"),
        ("refer", 10, "Section 3"),
        ("maybe", 0, "Section 3"),
        ("approve", -5, "Section 3"),
        ("decline", 0, ""),
    ],
)
def test_invalid_decisions(client, decision, payout, section):
    start(client, "CLM-1001")
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": decision,
            "payout": payout,
            "section": section,
            "reason": "Because.",
        },
    )
    assert response.status_code == 422
    assert client.get("/api/claims/CLM-1001").json()["decision"] is None


def test_approve_and_pay_within_the_limit(client):
    start(client, "CLM-1001")
    claim = decide(client, "CLM-1001", "approve", 420.0).json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420.0
    assert claim["payment"] is None
    response = pay(client, "CLM-1001", 420.0)
    assert response.status_code == 200
    assert response.json()["payment"]["amount"] == 420.0
    assert response.json()["payment"]["signed_off_by"] is None
    assert client.get("/api/claims/CLM-1001").json() == response.json()


def test_queue_shows_the_decision(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001", "approve", 420.0)
    first = client.get("/api/claims").json()[0]
    assert (first["status"], first["decision"], first["payout"]) == (
        "decided",
        "approve",
        420.0,
    )


def test_payment_must_match_the_payout(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001", "approve", 420.0)
    response = pay(client, "CLM-1001", 500.0)
    assert response.status_code == 422
    assert (
        response.json()["detail"] == "The amount must be the approved payout of $420.00"
    )
    assert client.get("/api/claims/CLM-1001").json()["payment"] is None


def test_exactly_the_limit_needs_no_sign_off(client):
    start(client, "CLM-1002")
    assert decide(client, "CLM-1002", "approve", 1000.0).json()["status"] == "decided"
    assert pay(client, "CLM-1002", 1000.0).status_code == 200


def test_over_the_limit_waits_for_sign_off(client):
    start(client, "CLM-1002")
    claim = decide(client, "CLM-1002", "approve", 1350.0).json()
    assert claim["status"] == "waiting_for_sign_off"
    response = pay(client, "CLM-1002", 1350.0)
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "A payout over $1,000.00 needs a handler's sign-off"
    )
    assert client.get("/api/claims/CLM-1002").json()["payment"] is None


def test_sign_off(client, told):
    held(client, "CLM-1002")
    assert sign_off(client, "CLM-1002", "HND-99").status_code == 404
    claim = sign_off(client, "CLM-1002", "HND-01").json()
    assert (claim["status"], claim["payment"]) == ("in_progress", None)
    assert claim["sign_off"]["signed_off_by"] == "Dana Whitfield"
    assert claim["sign_off"]["signed_off_at"]
    assert told == ["CLM-1002"]
    assert sign_off(client, "CLM-1002", "HND-01").status_code == 409
    assert [c["claim_id"] for c in client.get("/api/unfinished-claims").json()] == [
        "CLM-1002"
    ]


def test_a_signed_off_claim_is_paid_with_the_time_of_its_sign_off(client, monkeypatch):
    held(client, "CLM-1002")
    monkeypatch.setattr(main, "now", lambda: "2026-12-25T10:00:00+00:00")
    sign_off(client, "CLM-1002", "HND-01")
    monkeypatch.setattr(main, "now", lambda: "2026-12-25T10:00:04+00:00")
    assert pay(client, "CLM-1002", 1000.0).status_code == 422
    claim = pay(client, "CLM-1002", 1350.0).json()
    assert claim["status"] == "decided"
    assert claim["payment"] == {
        "amount": 1350.0,
        "paid_at": "2026-12-25T10:00:04+00:00",
        "signed_off_by": "Dana Whitfield",
        "signed_off_at": "2026-12-25T10:00:00+00:00",
    }
    assert pay(client, "CLM-1002", 1350.0).json() == claim
    assert pay(client, "CLM-1002", 1000.0).status_code == 409


def test_the_agent_is_told_at_the_address_in_the_settings(monkeypatch):
    called = []

    def post(url, timeout):
        called.append((url, timeout))
        return httpx.Response(202, request=httpx.Request("POST", url))

    monkeypatch.setattr(main.httpx, "post", post)
    tell_agent("CLM-1002")
    monkeypatch.setenv("UNDERCOVER_AGENT", "http://127.0.0.1:9000")
    tell_agent("CLM-1002")
    assert called == [
        ("http://127.0.0.1:8002/claims/CLM-1002/resume", 5),
        ("http://127.0.0.1:9000/claims/CLM-1002/resume", 5),
    ]


def test_a_sign_off_stands_when_the_agent_is_down(client, monkeypatch, caplog):
    def post(url, timeout):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(main.httpx, "post", post)
    monkeypatch.setattr(main, "tell_agent", tell_agent)
    held(client, "CLM-1002")
    assert sign_off(client, "CLM-1002", "HND-01").status_code == 200
    claim = client.get("/api/claims/CLM-1002").json()
    assert (claim["status"], claim["payment"]) == ("in_progress", None)
    assert "CLM-1002 is signed off: Connection refused" in caplog.text


def test_a_repeated_payment_changes_nothing(client):
    approved(client, "CLM-1001")
    paid = pay(client, "CLM-1001", 420.0).json()
    again = pay(client, "CLM-1001", 420.0)
    assert (again.status_code, again.json()) == (200, paid)
    different = pay(client, "CLM-1001", 419.0)
    assert different.status_code == 409
    assert different.json()["detail"] == "Claim CLM-1001 has already been paid"
    assert client.get("/api/claims/CLM-1001").json() == paid


def test_a_repeated_decision_changes_nothing(client):
    start(client, "CLM-1001")
    first = decide(client, "CLM-1001", "approve", 420.0).json()
    again = decide(client, "CLM-1001", "approve", 420.0)
    assert (again.status_code, again.json()) == (200, first)
    assert decide(client, "CLM-1001", "approve", 400.0).status_code == 409
    assert decide(client, "CLM-1001", "decline", 0).status_code == 409
    reasoned = {
        "decision": "approve",
        "payout": 420.0,
        "section": "Section 3, Trip Delay",
        "reason": "Another reason.",
    }
    response = client.post("/api/claims/CLM-1001/decision", json=reasoned)
    assert response.status_code == 409
    assert client.get("/api/claims/CLM-1001").json() == first


def test_a_repeated_decision_on_a_held_claim_changes_nothing(client):
    held(client, "CLM-1002")
    again = decide(client, "CLM-1002", "approve", 1350.0)
    assert again.status_code == 200
    assert again.json()["status"] == "waiting_for_sign_off"


def test_a_decided_claim_cant_fail_or_go_back(client):
    approved(client, "CLM-1001")
    assert fail(client, "CLM-1001").status_code == 409
    assert give_back(client, "CLM-1001").status_code == 409
    assert client.get("/api/claims/CLM-1001").json()["failures"] == 0


def test_list_unfinished_claims(client):
    start(client, "CLM-1005")
    approved(client, "CLM-1001")
    held(client, "CLM-1002")
    start(client, "CLM-1003")
    decide(client, "CLM-1003", "decline", 0)
    approved(client, "CLM-1004")
    pay(client, "CLM-1004", 420.0)
    unfinished = client.get("/api/unfinished-claims").json()
    assert [c["claim_id"] for c in unfinished] == ["CLM-1001", "CLM-1005"]
    assert unfinished[1] == client.get("/api/claims/CLM-1005").json()


def test_sign_off_needs_a_claim_waiting_for_it(client):
    assert sign_off(client, "CLM-1001", "HND-01").status_code == 409
    start(client, "CLM-1001")
    decide(client, "CLM-1001", "approve", 420.0)
    assert sign_off(client, "CLM-1001", "HND-01").status_code == 409


def test_sign_off_needs_a_handler_who_can_approve(client, database):
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE handlers SET can_approve_over_limit = 0")
    start(client, "CLM-1002")
    decide(client, "CLM-1002", "approve", 1350.0)
    response = sign_off(client, "CLM-1002", "HND-02")
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Marcus Oyelaran can't sign off payouts over $1,000.00"
    )


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_declines_and_referrals_are_decided_and_unpaid(client, decision):
    start(client, "CLM-1003")
    claim = decide(client, "CLM-1003", decision, 0).json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == decision
    assert pay(client, "CLM-1003", 10.0).status_code == 409


def test_pay_needs_an_approval(client):
    start(client, "CLM-1001")
    assert pay(client, "CLM-1001", 420.0).status_code == 409


def held(client, claim_id):
    start(client, claim_id)
    decide(client, claim_id, "approve", 1350.0)


def approved(client, claim_id):
    start(client, claim_id)
    decide(client, claim_id, "approve", 420.0)


def paid(client, claim_id):
    approved(client, claim_id)
    pay(client, claim_id, 420.0)


def declined(client, claim_id):
    start(client, claim_id)
    decide(client, claim_id, "decline", 0)


def signed_off(client, claim_id):
    held(client, claim_id)
    sign_off(client, claim_id, "HND-01")


STATES = {
    "waiting": lambda client, claim_id: None,
    "in_progress": start,
    "waiting_for_sign_off": held,
    "signed_off": signed_off,
    "approved_and_unpaid": approved,
    "paid": paid,
    "declined": declined,
    "left_for_handler": left,
}

OPERATIONS = {
    "start": start,
    "decide": lambda client, claim_id: decide(client, claim_id, "decline", 0),
    "pay": lambda client, claim_id: pay(client, claim_id, 420.0),
    "sign_off": lambda client, claim_id: sign_off(client, claim_id, "HND-01"),
    "return": give_back,
    "fail": fail,
}

ALLOWED = {
    ("waiting", "start"),
    ("in_progress", "decide"),
    ("in_progress", "return"),
    ("in_progress", "fail"),
    ("waiting_for_sign_off", "sign_off"),
    ("approved_and_unpaid", "pay"),
}

# Asking for what's already done changes nothing and isn't refused.
REPEATS = {("paid", "pay"), ("declined", "decide")}
# A held payout refuses every payment, and a signed-off one any other amount.
PAYMENT_REFUSALS = {("waiting_for_sign_off", "pay"): 403, ("signed_off", "pay"): 422}


@pytest.mark.parametrize(("state", "operation"), sorted(REPEATS))
def test_a_repeat_changes_nothing(client, state, operation):
    STATES[state](client, "CLM-1001")
    before = client.get("/api/claims/CLM-1001").json()
    response = OPERATIONS[operation](client, "CLM-1001")
    assert (response.status_code, response.json()) == (200, before)


@pytest.mark.parametrize(
    ("state", "operation"),
    [(s, o) for s in STATES for o in OPERATIONS if (s, o) not in ALLOWED | REPEATS],
)
def test_every_move_not_allowed_is_refused(client, state, operation):
    STATES[state](client, "CLM-1001")
    before = client.get("/api/claims/CLM-1001").json()
    response = OPERATIONS[operation](client, "CLM-1001")
    assert response.status_code == PAYMENT_REFUSALS.get((state, operation), 409)
    assert client.get("/api/claims/CLM-1001").json() == before


def test_a_cent_over_the_limit_waits_for_sign_off(client):
    start(client, "CLM-1002")
    claim = decide(client, "CLM-1002", "approve", 1000.01).json()
    assert claim["status"] == "waiting_for_sign_off"


@pytest.mark.parametrize("amount", [0.01, 1350.0, 1351.0])
def test_a_held_payout_refuses_every_amount(client, amount):
    held(client, "CLM-1002")
    assert pay(client, "CLM-1002", amount).status_code == 403
    assert client.get("/api/claims/CLM-1002").json()["payment"] is None


@pytest.mark.parametrize("amount", [0, -5])
def test_a_payment_must_be_above_zero(client, amount):
    held(client, "CLM-1002")
    assert pay(client, "CLM-1002", amount).status_code == 422


@pytest.mark.parametrize(
    ("state", "claim_id", "amount", "status"),
    [
        ("waiting", "CLM-9999", 0, 422),
        ("waiting", "CLM-9999", 420.0, 404),
        ("declined", "CLM-1001", 999.0, 409),
        ("paid", "CLM-1001", 999.0, 409),
        ("waiting_for_sign_off", "CLM-1001", 999.0, 403),
        ("approved_and_unpaid", "CLM-1001", 999.0, 422),
    ],
)
def test_payment_refusals_come_in_order(client, state, claim_id, amount, status):
    STATES[state](client, "CLM-1001")
    assert pay(client, claim_id, amount).status_code == status


def test_list_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]
    assert all(h["can_approve_over_limit"] for h in handlers)
