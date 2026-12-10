"""Scoring, on made-up labels and decisions. These tests never read data/evals/."""

import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from backend.database import DATA
from backend.main import app
from scoring import __main__ as cli
from scoring.score import (
    build_held_out,
    fetch_decisions,
    meets_targets,
    names_a_section,
    report,
    score,
    sentences,
    wording_sections,
)

SECTIONS = {3: "trip delay", 5: "baggage and personal effects"}
REASON = "The delay was covered. The receipts add up."


def label(decision, payout, difficulty="routine"):
    return {"decision": decision, "payout": payout, "difficulty": difficulty}


def recorded(decision, payout, reason=REASON, section="Section 3, Trip Delay"):
    return {
        "decision": decision,
        "payout": payout,
        "reason": reason,
        "section": section,
    }


def test_a_matching_decision_and_payout_are_right():
    [result] = score(
        {"C-1": recorded("approve", 420.0)}, {"C-1": label("approve", 420.0)}, SECTIONS
    )
    assert result.decision_right
    assert result.payout_right
    assert result.reason_length_ok
    assert result.section_ok


@pytest.mark.parametrize(("payout", "right"), [(420.01, True), (420.02, False)])
def test_a_payout_is_right_to_the_cent(payout, right):
    [result] = score(
        {"C-1": recorded("approve", payout)}, {"C-1": label("approve", 420.0)}, SECTIONS
    )
    assert result.payout_right is right


def test_the_decision_and_the_payout_are_scored_separately():
    [result] = score(
        {"C-1": recorded("refer", 0)}, {"C-1": label("decline", 0)}, SECTIONS
    )
    assert not result.decision_right
    assert result.payout_right


def test_an_undecided_claim_is_wrong():
    [result] = score({"C-1": None}, {"C-1": label("approve", 420.0)}, SECTIONS)
    assert result.decision is None
    assert not result.decision_right
    assert not result.payout_right
    assert not result.reason_length_ok
    assert not result.section_ok


def test_manual_claims_count_toward_the_targets():
    labels = {f"C-{n}": label("approve", 100.0) for n in range(9)}
    labels["C-8"] = label("refer", 0, "manual")
    labels["C-9"] = label("refer", 0, "manual")
    decisions = {claim_id: recorded("approve", 100.0) for claim_id in labels}
    results = score(decisions, labels, SECTIONS)
    assert not meets_targets(results)
    assert "Headline (10 claims): decision 80%" in "\n".join(report(results))


def test_targets_missed_below_the_decision_target():
    labels = {f"C-{n}": label("decline", 0) for n in range(10)}
    decisions = {claim_id: recorded("decline", 0) for claim_id in labels}
    decisions["C-0"] = recorded("refer", 0)
    decisions["C-1"] = recorded("refer", 0)
    results = score(decisions, labels, SECTIONS)
    assert not meets_targets(results)
    assert report(results)[-1] == "Targets missed"


def test_targets_missed_below_the_payout_target():
    labels = {f"C-{n}": label("approve", 100.0) for n in range(10)}
    decisions = {claim_id: recorded("approve", 100.0) for claim_id in labels}
    for claim_id in ("C-0", "C-1"):
        decisions[claim_id] = recorded("approve", 90.0)
    assert not meets_targets(score(decisions, labels, SECTIONS))


def test_approving_a_claim_the_handler_declined_misses_the_targets():
    labels = {f"C-{n}": label("decline", 0) for n in range(20)}
    decisions = {claim_id: recorded("decline", 0) for claim_id in labels}
    decisions["C-0"] = recorded("approve", 50.0)
    results = score(decisions, labels, SECTIONS)
    assert results[0].paid_a_decline
    assert not meets_targets(results)


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("One.", 1),
        ("We pay $1,250.00 in full. The receipts add up.", 2),
        ("First. Second! Third?", 3),
        ("One. Two. Three. Four.", 4),
    ],
)
def test_sentences(text, count):
    assert sentences(text) == count


@pytest.mark.parametrize(
    ("section", "named"),
    [
        ("Section 3, Trip Delay", True),
        ("section 5", True),
        ("Baggage and Personal Effects", True),
        ("Section 99", False),
        ("The claims manual", False),
    ],
)
def test_names_a_section(section, named):
    assert names_a_section(section, SECTIONS) is named


def test_the_wording_has_twelve_sections():
    wording = (DATA / "policy_wording.md").read_text(encoding="utf-8")
    sections = wording_sections(wording)
    assert sorted(sections) == list(range(1, 13))
    assert sections[3] == "trip delay"


def test_the_report_has_a_line_per_claim_and_totals():
    labels = {
        "C-1": label("approve", 420.0),
        "C-2": label("refer", 0, "manual"),
    }
    lines = report(
        score({"C-1": recorded("approve", 420.0), "C-2": None}, labels, SECTIONS)
    )
    assert lines[0].startswith("C-1  routine  approve")
    assert "undecided" in lines[1]
    assert any(line.startswith("manual") for line in lines)
    assert any(line.startswith("Headline (2 claims): decision 50%") for line in lines)
    assert not any("without manual claims" in line for line in lines)
    assert lines[-1] == "Targets missed"


def test_decisions_come_from_the_backend(client):
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "t"})
    client.post(
        "/api/claims/CLM-1001/decision",
        json=recorded("decline", 0),
    )
    for _ in range(2):
        client.post("/api/claims/CLM-1003/start", json={"thread_id": "t"})
        client.post("/api/claims/CLM-1003/fail", json={"reason": "Timed out"})
    found = fetch_decisions(client, ["CLM-1001", "CLM-1002", "CLM-1003"])
    decided = found["CLM-1001"]
    assert decided is not None
    assert decided["decision"] == "decline"
    assert found["CLM-1002"] is None
    assert found["CLM-1003"] is None
    labels = {c: label("refer", 0) for c in found}
    left = score(found, labels, SECTIONS)[2]
    assert (left.decision, left.decision_right) == (None, False)


def held_out_claims(tmp_path):
    claim = json.loads((DATA / "claims.json").read_text(encoding="utf-8"))[0]
    claims = [claim | {"claim_id": f"CLM-HO{n}"} for n in (1, 2)]
    path = tmp_path / "held_out_claims.json"
    path.write_text(json.dumps(claims), encoding="utf-8")
    return path


def test_the_held_out_store_holds_only_the_held_out_claims(tmp_path):
    store = tmp_path / "held_out.db"
    assert build_held_out(store, held_out_claims(tmp_path)) == 2
    with closing(sqlite3.connect(store)) as db:
        claims = db.execute("SELECT claim_id, status FROM claims").fetchall()
        decisions = db.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
    assert sorted(claims) == [("CLM-HO1", "waiting"), ("CLM-HO2", "waiting")]
    assert decisions == 0


@pytest.fixture
def served(client, monkeypatch):
    """Send the scoring command's requests to the test backend."""
    monkeypatch.setattr(cli.httpx, "Client", lambda **kwargs: TestClient(app))
    return client


@pytest.mark.parametrize(("args", "held_out"), [([], False), (["--held-out"], True)])
def test_the_command_scores_and_exits(served, monkeypatch, capsys, args, held_out):
    client = served
    asked = []

    def load_labels(held_out):
        asked.append(held_out)
        return {"CLM-1001": label("refer", 0)}

    monkeypatch.setattr(cli, "load_labels", load_labels)
    assert cli.main(args) == 1
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "t"})
    client.post("/api/claims/CLM-1001/decision", json=recorded("refer", 0))
    assert cli.main(args) == 0
    assert asked == [held_out, held_out]
    assert capsys.readouterr().out.rstrip().endswith("Targets met")


def test_the_command_builds_the_held_out_store(tmp_path, monkeypatch, capsys):
    held_out_claims(tmp_path)
    monkeypatch.setattr(cli, "EVALS", tmp_path)
    monkeypatch.setattr(cli, "HELD_OUT_DB", tmp_path / "held_out.db")
    assert cli.main(["build-held-out"]) == 0
    assert capsys.readouterr().out == (
        "Built held_out.db with 2 held-out claims waiting\n"
    )
