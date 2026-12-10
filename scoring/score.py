"""Score the agent's decisions against the handlers' decisions in data/evals/.

Only this package reads data/evals/. The backend and the agent never import it.
"""

import json
import re
import sqlite3
from collections import defaultdict
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from backend.database import DATA, seed

BACKEND_URL = "http://localhost:8000"
EVALS = DATA / "evals"
LABELS = {False: "decisions.json", True: "held_out_decisions.json"}

# The targets accepted in docs/SPEC.md (NFR-QUAL-01, Q-01). Manual claims
# are reported but don't count toward them (Q-02).
TARGETS = {"decision": 0.90, "payout": 0.85}
PAYOUT_TOLERANCE = 0.01
# The brief asks for two or three sentences (INT-06). Reported, never a target.
REASON_SENTENCES = range(2, 4)


@dataclass
class Result:
    claim_id: str
    difficulty: str
    expected: str
    expected_payout: float
    decision: str | None
    payout: float | None
    decision_right: bool
    payout_right: bool
    paid_a_decline: bool
    reason_length_ok: bool
    section_ok: bool


def wording_sections(wording: str) -> dict[int, str]:
    """Map each numbered section of the policy wording to its title."""
    return {
        int(number): title.strip().lower()
        for number, title in re.findall(r"^## (\d+)\. (.+)$", wording, re.M)
    }


def names_a_section(section: str, sections: Mapping[int, str]) -> bool:
    """Whether a decision's section names one of the wording's sections."""
    numbers = {int(n) for n in re.findall(r"section\s+(\d+)", section, re.I)}
    titles = [title for title in sections.values() if title in section.lower()]
    return bool(numbers & set(sections)) or bool(titles)


def sentences(text: str) -> int:
    """Count the sentences in a reason, leaving amounts such as $1,250.00 whole."""
    return len([s for s in re.split(r"[.!?](?=\s|$)", text.strip()) if s.strip()])


def score(
    recorded: Mapping[str, Mapping[str, Any] | None],
    labels: Mapping[str, Mapping[str, Any]],
    sections: Mapping[int, str],
) -> list[Result]:
    """Compare each recorded decision with the handler's. A claim with no
    decision counts as wrong, so a failed run can't raise the score."""
    results = []
    for claim_id, label in sorted(labels.items()):
        decision = recorded.get(claim_id)
        kind = decision["decision"] if decision else None
        payout = decision["payout"] if decision else None
        results.append(
            Result(
                claim_id=claim_id,
                difficulty=label["difficulty"],
                expected=label["decision"],
                expected_payout=label["payout"],
                decision=kind,
                payout=payout,
                decision_right=kind == label["decision"],
                payout_right=payout is not None
                and abs(payout - label["payout"]) <= PAYOUT_TOLERANCE,
                paid_a_decline=label["decision"] == "decline" and kind == "approve",
                reason_length_ok=bool(decision)
                and sentences(decision["reason"]) in REASON_SENTENCES,
                section_ok=bool(decision)
                and names_a_section(decision["section"], sections),
            )
        )
    return results


def rate(results: list[Result], field: str) -> float:
    """The share of results where field is true, or 0 when there are none."""
    return sum(getattr(r, field) for r in results) / len(results) if results else 0.0


def headline(results: list[Result]) -> list[Result]:
    """The results that count toward the targets: every claim but manual ones."""
    return [r for r in results if r.difficulty != "manual"]


def meets_targets(results: list[Result]) -> bool:
    """Whether the headline results meet every accepted target."""
    counted = headline(results)
    return (
        rate(counted, "decision_right") >= TARGETS["decision"]
        and rate(counted, "payout_right") >= TARGETS["payout"]
        and not any(r.paid_a_decline for r in results)
    )


def money(amount: float | None) -> str:
    return "none" if amount is None else f"${amount:,.2f}"


def right(flag: bool) -> str:
    return "right" if flag else "wrong"


def report(results: list[Result]) -> list[str]:
    """The report's lines: one per claim, then totals by difficulty and overall."""
    lines = [
        f"{r.claim_id}  {r.difficulty:<8} {r.decision or 'undecided':<9}"
        f" (handler {r.expected:<7}) {right(r.decision_right)}  "
        f"{money(r.payout)} (handler {money(r.expected_payout)}) "
        f"{right(r.payout_right)}"
        for r in results
    ]
    groups: dict[str, list[Result]] = defaultdict(list)
    for r in results:
        groups[r.difficulty].append(r)
    lines.append("")
    for difficulty in sorted(groups):
        group = groups[difficulty]
        lines.append(
            f"{difficulty:<8} {len(group):>2} claims  "
            f"decision {rate(group, 'decision_right'):.0%}  "
            f"payout {rate(group, 'payout_right'):.0%}"
        )
    counted = headline(results)
    lines += [
        "",
        f"Headline, without manual claims ({len(counted)} claims): "
        f"decision {rate(counted, 'decision_right'):.0%} "
        f"(target {TARGETS['decision']:.0%}), "
        f"payout {rate(counted, 'payout_right'):.0%} "
        f"(target {TARGETS['payout']:.0%})",
        f"Handler-declined claims approved: "
        f"{sum(r.paid_a_decline for r in results)} (target 0)",
        f"Reasons of two or three sentences: "
        f"{sum(r.reason_length_ok for r in results)} of {len(results)}",
        f"Sections that name the wording: "
        f"{sum(r.section_ok for r in results)} of {len(results)}",
        "Targets met" if meets_targets(results) else "Targets missed",
    ]
    return lines


def load_labels(held_out: bool) -> dict[str, dict[str, Any]]:
    """The handlers' decisions on the queue or the held-out claims, by claim id."""
    labels = json.loads((EVALS / LABELS[held_out]).read_text(encoding="utf-8"))
    return {label["claim_id"]: label for label in labels}


def fetch_decisions(
    client: httpx.Client, claim_ids: list[str]
) -> dict[str, dict[str, Any] | None]:
    """The recorded decision on each claim, through the backend's API."""
    found = {}
    for claim_id in claim_ids:
        response = client.get(f"/api/claims/{claim_id}")
        response.raise_for_status()
        found[claim_id] = response.json()["decision"]
    return found


def build_held_out(path: Path, claims_file: Path) -> int:
    """Build a store at path with the held-out claims in place of the queue.
    The held-out decisions are never loaded."""
    seed(path)
    claims = json.loads(claims_file.read_text(encoding="utf-8"))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM claims")
        db.executemany(
            "INSERT INTO claims (claim_id, customer_id, record, status)"
            " VALUES (?, ?, ?, 'waiting')",
            [(c["claim_id"], c["customer_id"], json.dumps(c)) for c in claims],
        )
    return len(claims)
