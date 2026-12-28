"""Evaluations: the agent's work on copies of labelled claims, scored against the
handlers' decisions.

Only this file reads the answer key in data/evals/, as the database is seeded, or
queries it. Only list_evaluations and get_evaluation return anything that comes from
it, so no claim operation, step or prompt holds any of it (SEC-03). The judge gets the
handlers' reasons from here, and nothing else does.
"""

from collections.abc import Sequence
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Double,
    ForeignKey,
    RowMapping,
    Table,
    Text,
    insert,
    select,
)

from backend import agent_service, judge
from backend.auth import SignedIn
from backend.common import Database, Statement
from backend.configurations import only_model
from backend.database import (
    claim_rows,
    claims,
    customers,
    decisions,
    engine,
    load,
    metadata,
    run_claims,
    runs,
)
from backend.models import (
    CreatedEvaluation,
    Evaluation,
    EvaluationClaim,
    EvaluationSummary,
    Grade,
    JudgedGrade,
    Label,
    Measures,
    Run,
    StartEvaluationRequest,
)
from backend.runs import (
    RunId,
    create_run,
    find_run,
    finish,
    run_claim_view,
    to_run,
    total,
)

router = APIRouter(prefix="/api")

held_out_claims = Table(
    "held_out_claims",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("customer_id", ForeignKey(customers.c.customer_id), nullable=False),
    Column("record", JSON, nullable=False),
)
# The handler's decision on each labelled claim, with the reason and the reference that
# the judge compares the agent's with, and nothing else from the answer key.
labels = Table(
    "labels",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("claim_set", Text, nullable=False),
    Column("decision", Text, nullable=False),
    Column("payout", Double, nullable=False),
    Column("reason", Text, nullable=False),
    Column("reference", Text, nullable=False),
    Column("tiny", Boolean, nullable=False),
)
# The judge's grade of the agent's explanation on an evaluation's copy.
grades = Table(
    "grades",
    metadata,
    Column("claim_id", ForeignKey(claims.c.claim_id), primary_key=True),
    Column("score", Double, nullable=False),
    Column("letter", Text, nullable=False),
    Column("same_grounds", Double, nullable=False),
    Column("same_section", Double, nullable=False),
    Column("cost", Double),
)

LABELS = {
    "evaluation": "evals/decisions.json",
    "held_out": "evals/held_out_decisions.json",
}

# What a mistake costs UnderCover, as our team's labs count it.
WRONGFUL_DECLINE = 1500.0
NEEDLESS_REFERRAL = 50.0
# A payout this close to the handler's is right.
CLOSE_ENOUGH = 1.0

# A claim the agent didn't decide has explained nothing.
UNEXPLAINED = JudgedGrade(
    score=0, letter="F", same_grounds=0, same_section=0, cost=None
)

# The claims of each evaluation in order, with the handler's decision beside each, and
# the grade of the agent's explanation.
evaluation_view = (
    run_claim_view.add_columns(
        claims.c.source_id,
        decisions.c.reason,
        labels.c.decision.label("handler_decision"),
        labels.c.payout.label("handler_payout"),
        *grades.c["score", "letter", "same_grounds", "same_section"],
        grades.c.cost.label("judge_cost"),
    )
    .join(labels, labels.c.claim_id == claims.c.source_id)
    .outerjoin(grades, grades.c.claim_id == claims.c.claim_id)
)
# What the judge compares, which leaves this file only for the judge.
explanation_view = evaluation_view.with_only_columns(
    claims.c.claim_id,
    *decisions.c["decision", "reason", "section"],
    labels.c.decision.label("handler_decision"),
    labels.c.reason.label("handler_reason"),
    labels.c.reference,
)


def answer_rows() -> dict[Table, list[dict[str, Any]]]:
    """The held-out claims and the handlers' decisions, as rows for the seed."""
    return {
        held_out_claims: claim_rows(load("evals/held_out_claims.json")),
        labels: [
            Label(**record).model_dump() | {"claim_set": claim_set}
            for claim_set, file in LABELS.items()
            for record in load(file)
        ],
    }


def score(row: RowMapping) -> dict[str, Any]:
    """Compare the agent's decision on a claim with the handler's. A claim that the
    agent didn't decide counts as a referral."""
    decision, payout = row["decision"] or "refer", row["payout"] or 0.0
    matches = decision == row["handler_decision"]
    difference = round(abs(payout - row["handler_payout"]), 2)
    if matches:
        mistake = difference if decision == "approve" else 0.0
    else:
        mistake = {
            "decline": WRONGFUL_DECLINE,
            "approve": payout,
            "refer": NEEDLESS_REFERRAL,
        }[decision]
    return {
        "decision_right": matches,
        "right": matches and difference <= CLOSE_ENOUGH,
        "mistake_cost": mistake,
        "straight_through": decision != "refer",
    }


def grade_claims(rows: Sequence[RowMapping]) -> list[dict[str, Any]]:
    """Grade the agent's explanation on each claim, as rows for the database."""
    decided = {row["claim_id"]: row for row in rows if row["decision"]}
    graded = judge.grade(
        {
            claim_id: {
                "handler": {
                    "decision": row["handler_decision"],
                    "reason": row["handler_reason"],
                    "reference": row["reference"],
                },
                "agent": {
                    name: row[name] for name in ("decision", "reason", "section")
                },
            }
            for claim_id, row in decided.items()
        }
    )
    if not only_model():
        undecided = [row["claim_id"] for row in rows if not row["decision"]]
        graded |= dict.fromkeys(undecided, UNEXPLAINED)
    return [{"claim_id": c, **grade.model_dump()} for c, grade in graded.items()]


def average_grade(rows: list[RowMapping]) -> float | None:
    """The average grade of the claims that were graded, or nothing when the judge
    graded none of the ones it was asked about, whatever the undecided ones got."""
    decided = [row for row in rows if row["decision"]]
    if decided and all(row["score"] is None for row in decided):
        return None
    known = [row["score"] for row in rows if row["score"] is not None]
    return sum(known) / len(known) if known else None


def measure(rows: list[RowMapping]) -> Measures:
    """Score a finished evaluation over every one of its claims."""
    scores = [score(row) for row in rows]

    def share(name: str) -> float:
        return sum(s[name] for s in scores) / len(scores)

    def average(name: str) -> float | None:
        known = [row[name] for row in rows if row[name] is not None]
        return sum(known) / len(known) if known else None

    return Measures(
        decision_accuracy=share("decision_right"),
        accuracy=share("right"),
        mistake_cost=round(sum(s["mistake_cost"] for s in scores), 2),
        straight_through=share("straight_through"),
        grade=average_grade(rows),
        cost_per_claim=average("cost"),
        seconds_per_claim=average("seconds"),
    )


def summarize(run: RowMapping, rows: list[RowMapping]) -> EvaluationSummary:
    """An evaluation's line on the scoreboard. One that stopped has no measures,
    because every claim it never reached would count as a referral."""
    return EvaluationSummary(
        **to_run(run).model_dump(),
        claim_set=run["claim_set"],
        tiny=run["tiny"],
        cost=total(rows, "cost"),
        judge_cost=total(rows, "judge_cost"),
        measures=measure(rows) if run["status"] == "finished" else None,
    )


@router.post("/evaluations/start", status_code=202, operation_id="start_evaluation")
def start_evaluation(
    _: SignedIn, request: StartEvaluationRequest
) -> StartEvaluationRequest:
    """Ask the agent to work copies of a labelled set of claims, or its tiny five."""
    agent_service.start("/evaluations", request.model_dump())
    return request


@router.post("/evaluations", operation_id="create_evaluation")
def create_evaluation(
    request: StartEvaluationRequest, db: Database
) -> CreatedEvaluation:
    """Create an evaluation, with its own copy of each claim in the set."""
    run = create_run(db, kind="evaluation", **request.model_dump())
    source = claims if request.claim_set == "evaluation" else held_out_claims
    chosen = (
        select(source.c.customer_id, source.c.record)
        .join(labels, labels.c.claim_id == source.c.claim_id)
        .where(labels.c.claim_set == request.claim_set)
    )
    if request.tiny:
        chosen = chosen.where(labels.c.tiny)
    originals = sorted(
        db.execute(chosen).mappings(),
        key=lambda row: (row["record"]["submitted_on"], row["record"]["claim_id"]),
    )
    run_id = run["run_id"]
    copies = []
    for row in originals:
        source_id = row["record"]["claim_id"]
        claim_id = f"{source_id}-{run_id}"
        copies.append(
            {
                "claim_id": claim_id,
                "customer_id": row["customer_id"],
                "record": row["record"] | {"claim_id": claim_id},
                "run_id": run_id,
                "source_id": source_id,
            }
        )
    db.execute(insert(claims), copies)
    claim_ids = [copy["claim_id"] for copy in copies]
    db.execute(
        insert(run_claims),
        [
            {"run_id": run_id, "position": position, "claim_id": claim_id}
            for position, claim_id in enumerate(claim_ids)
        ],
    )
    return CreatedEvaluation(**to_run(run).model_dump(), claim_ids=claim_ids)


@router.post("/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: RunId) -> Run:
    """Finish a running run, after grading the explanations in an evaluation."""
    with engine().connect() as db:
        run = find_run(db, run_id)
        if run["status"] != "running":
            raise HTTPException(409, f"Run {run_id} is not running")
        query = explanation_view.where(run_claims.c.run_id == run_id)
        rows = db.execute(query).mappings().all()
    # No connection is held while the judge works. A dispatch's claims have no labels,
    # so none of them is graded.
    graded = grade_claims(rows)
    with engine().begin() as db:
        finished = finish(db, run_id)
        if graded:
            db.execute(insert(grades), graded)
    return finished


@router.get("/evaluations", operation_id="list_evaluations")
def list_evaluations(db: Statement) -> list[EvaluationSummary]:
    """List the evaluations, newest first, each with its measures."""
    query = select(runs).where(runs.c.kind == "evaluation")
    found = db.execute(query.order_by(runs.c.run_id.desc())).mappings().all()
    rows: dict[int, list[RowMapping]] = {run["run_id"]: [] for run in found}
    for row in db.execute(evaluation_view).mappings():
        if row["run_id"] in rows:
            rows[row["run_id"]].append(row)
    return [summarize(run, rows[run["run_id"]]) for run in found]


@router.get("/evaluations/{run_id}", operation_id="get_evaluation")
def get_evaluation(run_id: RunId, db: Statement) -> Evaluation:
    """Get one evaluation: each claim, with the handler's decision and the agent's."""
    query = select(runs).where(runs.c.run_id == run_id, runs.c.kind == "evaluation")
    run = db.execute(query).mappings().one_or_none()
    if run is None:
        raise HTTPException(404, f"Evaluation {run_id} not found")
    query = evaluation_view.where(run_claims.c.run_id == run_id)
    rows = list(db.execute(query).mappings())
    return Evaluation(
        **summarize(run, rows).model_dump(),
        claims=[
            EvaluationClaim(
                **row,
                **score(row),
                grade=Grade(**row) if row["score"] is not None else None,
            )
            for row in rows
        ],
    )
