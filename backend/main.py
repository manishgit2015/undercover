"""The UnderCover backend."""

import json
import re
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

from backend.database import connect, database_path, seed
from backend.models import (
    Claim,
    ClaimSummary,
    Decision,
    DecisionRequest,
    FailRequest,
    FinishRunRequest,
    Handler,
    Instructions,
    Payment,
    PaymentRequest,
    Payout,
    PayoutRequest,
    Policy,
    PreviousClaim,
    Run,
    Section,
    SectionRef,
    SignOffRequest,
    StartRequest,
    StartRunRequest,
    Step,
    StepRequest,
    Todo,
    TodosRequest,
)
from backend.payout import Terms, work_out_payout

INSTRUCTIONS = Path(__file__).parent / "instructions"
# A claim that fails this many times is left for a handler.
MAX_FAILURES = 2
STOPPED_PARTWAY = "The run working it stopped partway"
# The documents the agent can look up, and the setting that holds each.
DOCUMENTS = {"wording": "policy_wording", "manual": "claims_manual"}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database on startup if it doesn't exist yet."""
    if not database_path().exists():
        seed(database_path())
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def database() -> Iterator[sqlite3.Connection]:
    """Open the database for one request and commit if the request succeeds."""
    with closing(connect()) as connection, connection:
        yield connection


Database = Annotated[sqlite3.Connection, Depends(database)]


def now() -> str:
    """Return the current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def dollars(amount: float) -> str:
    """Format an amount like $1,250.00."""
    return f"${amount:,.2f}"


def approval_limit(db: sqlite3.Connection) -> float:
    """Return the largest payout that can be paid without a handler's sign-off."""
    return db.execute("SELECT payout_approval_limit FROM settings").fetchone()[0]


def find_claim(db: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return one claim's row, or raise a 404."""
    row = db.execute(
        "SELECT * FROM claim_view WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Claim {claim_id} not found")
    return row


def to_summary(row: sqlite3.Row) -> ClaimSummary:
    """Build a claim's line in the queue from its row."""
    return ClaimSummary(
        **json.loads(row["record"])
        | {
            "status": row["status"],
            "customer_name": row["customer_name"],
            "decision": row["decision"],
            "payout": row["payout"],
        }
    )


def to_claim(row: sqlite3.Row) -> Claim:
    """Build a claim in full, with its decision and payment, from its row."""
    decision = None
    if row["decision"] is not None:
        decision = Decision(**{field: row[field] for field in Decision.model_fields})
    payment = None
    if row["paid_at"] is not None:
        payment = Payment(**{field: row[field] for field in Payment.model_fields})
    return Claim(
        **json.loads(row["record"])
        | {
            "status": row["status"],
            "customer_name": row["customer_name"],
            "thread_id": row["thread_id"],
            "failures": row["failures"],
            "failure": row["failure"],
            "decision": decision,
            "payment": payment,
        }
    )


def move(
    db: sqlite3.Connection, claim_id: str, old: str, new: str, refusal: str
) -> None:
    """Move a claim between states, or raise a 409 if another request moved it first."""
    changed = db.execute(
        "UPDATE claims SET status = ? WHERE claim_id = ? AND status = ?",
        (new, claim_id, old),
    ).rowcount
    if not changed:
        raise HTTPException(409, f"Claim {claim_id} {refusal}")


def pay(
    db: sqlite3.Connection, claim_id: str, amount: float, signed_off_by: str | None
) -> Payment:
    """Record a payment on a claim, or raise a 409 if it has already been paid."""
    payment = Payment(amount=amount, paid_at=now(), signed_off_by=signed_off_by)
    paid = db.execute(
        "INSERT OR IGNORE INTO payments VALUES (?, ?, ?, ?)",
        (claim_id, payment.amount, payment.paid_at, payment.signed_off_by),
    ).rowcount
    if not paid:
        raise HTTPException(409, f"Claim {claim_id} has already been paid")
    return payment


def fail(db: sqlite3.Connection, claim_id: str, reason: str) -> None:
    """Count a failure on a claim in progress, returning it to the queue or, on
    its last allowed failure, leaving it for a handler."""
    changed = db.execute(
        "UPDATE claims SET status = CASE WHEN failures + 1 >= ?"
        " THEN 'left_for_handler' ELSE 'waiting' END,"
        " failures = failures + 1, failure = ?, thread_id = NULL"
        " WHERE claim_id = ? AND status = 'in_progress'",
        (MAX_FAILURES, reason, claim_id),
    ).rowcount
    if not changed:
        raise HTTPException(409, f"Claim {claim_id} is not in progress")


def find_run(db: sqlite3.Connection, run_id: int) -> Run:
    """Return one run with its to-do list, or raise a 404."""
    row = db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Run {run_id} not found")
    todos = db.execute(
        "SELECT content, status FROM todos WHERE run_id = ? ORDER BY position",
        (run_id,),
    ).fetchall()
    return Run(**dict(row), todos=[Todo(**dict(todo)) for todo in todos])


def sections(document: str, text: str) -> list[Section]:
    """Split a document into its numbered sections, such as "## 9. Repeat claims"."""
    parts = re.split(r"^## (\d+)\. (.+)$", text, flags=re.MULTILINE)
    return [
        Section(document=document, number=int(number), title=title, text=body.strip())
        for number, title, body in zip(
            parts[1::3], parts[2::3], parts[3::3], strict=True
        )
    ]


def all_sections(db: sqlite3.Connection) -> list[Section]:
    """Every section of the policy wording, then of the claims manual."""
    settings = db.execute("SELECT * FROM settings").fetchone()
    return [
        section
        for document, column in DOCUMENTS.items()
        for section in sections(document, settings[column])
    ]


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Database) -> list[ClaimSummary]:
    """List every claim in the queue, in id order."""
    rows = db.execute("SELECT * FROM claim_view ORDER BY claim_id").fetchall()
    return [to_summary(row) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, db: Database) -> Claim:
    """Get one claim in full: the story, the items claimed and the documents."""
    return to_claim(find_claim(db, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Database) -> Policy:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    row = db.execute(
        "SELECT record FROM policies WHERE policy_id = ?", (policy_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Policy {policy_id} not found")
    return Policy(**json.loads(row["record"]))


@app.get("/api/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, db: Database) -> list[PreviousClaim]:
    """Get a customer's earlier claims, with the outcome and the amount paid."""
    row = db.execute(
        "SELECT record FROM customers WHERE customer_id = ?", (customer_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Customer {customer_id} not found")
    return [
        PreviousClaim(**claim) for claim in json.loads(row["record"])["previous_claims"]
    ]


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions for running the queue and for working a claim."""
    return Instructions(
        queue=(INSTRUCTIONS / "queue.md").read_text(encoding="utf-8"),
        claim=(INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
    )


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(db: Database) -> list[Handler]:
    """List the claims handlers."""
    rows = db.execute("SELECT * FROM handlers ORDER BY handler_id").fetchall()
    return [Handler(**dict(row)) for row in rows]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, request: StartRequest, db: Database) -> Claim:
    """Start work on a waiting claim, which moves it to in progress."""
    find_claim(db, claim_id)
    move(db, claim_id, "waiting", "in_progress", "is not waiting")
    db.execute(
        "UPDATE claims SET thread_id = ? WHERE claim_id = ?",
        (request.thread_id, claim_id),
    )
    return to_claim(find_claim(db, claim_id))


@app.post("/api/claims/{claim_id}/return", operation_id="return_claim")
def return_claim(claim_id: str, db: Database) -> Claim:
    """Return a claim stuck in progress to the queue, keeping its steps."""
    find_claim(db, claim_id)
    move(db, claim_id, "in_progress", "waiting", "is not in progress")
    db.execute("UPDATE claims SET thread_id = NULL WHERE claim_id = ?", (claim_id,))
    return to_claim(find_claim(db, claim_id))


@app.post("/api/claims/{claim_id}/fail", operation_id="fail_claim")
def fail_claim(claim_id: str, request: FailRequest, db: Database) -> Claim:
    """Count a failure on a claim in progress; a second leaves it for a handler."""
    find_claim(db, claim_id)
    fail(db, claim_id, request.reason)
    return to_claim(find_claim(db, claim_id))


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, request: StepRequest, db: Database) -> Step:
    """Record one step of the agent's work on a claim."""
    thread_id = find_claim(db, claim_id)["thread_id"]
    if thread_id is None:
        raise HTTPException(409, f"Claim {claim_id} has not been started")
    row = db.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, content, created_at)"
        " VALUES (?, ?, ?, ?, ?) RETURNING *",
        (claim_id, thread_id, request.kind, request.content, now()),
    ).fetchone()
    return Step(**dict(row))


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, db: Database) -> list[Step]:
    """List the steps of the agent's work on a claim, in order."""
    find_claim(db, claim_id)
    rows = db.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    ).fetchall()
    return [Step(**dict(row)) for row in rows]


@app.post("/api/claims/{claim_id}/payout", operation_id="calculate_payout")
def calculate_payout(claim_id: str, request: PayoutRequest, db: Database) -> Payout:
    """Work out the payout on an approved claim with UnderCover's payout rules."""
    claim = to_claim(find_claim(db, claim_id))
    settings = db.execute("SELECT * FROM settings").fetchone()
    terms = Terms(
        plans=json.loads(settings["plans"]),
        meal_allowance=settings["meal_allowance"],
        approval_limit=settings["payout_approval_limit"],
    )
    return work_out_payout(request, get_policy(claim.policy_id, db), terms)


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, request: DecisionRequest, db: Database) -> Claim:
    """Record the decision on a claim; an approval over the limit waits for sign-off."""
    find_claim(db, claim_id)
    payout = round(request.payout, 2)
    held = request.decision == "approve" and payout > approval_limit(db)
    status = "waiting_for_sign_off" if held else "decided"
    move(db, claim_id, "in_progress", status, "is not in progress")
    db.execute(
        "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
        (claim_id, request.decision, payout, request.section, request.reason, now()),
    )
    return to_claim(find_claim(db, claim_id))


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, request: PaymentRequest, db: Database) -> Payment:
    """Pay an approved claim its payout, unless it needs a handler's sign-off."""
    claim = find_claim(db, claim_id)
    if claim["decision"] != "approve":
        raise HTTPException(409, f"Claim {claim_id} has not been approved")
    if claim["paid_at"] is not None:
        raise HTTPException(409, f"Claim {claim_id} has already been paid")
    if claim["status"] == "waiting_for_sign_off":
        raise HTTPException(
            403,
            f"A payout over {dollars(approval_limit(db))} needs a handler's sign-off",
        )
    if round(request.amount, 2) != claim["payout"]:
        raise HTTPException(
            422, f"The amount must be the approved payout of {dollars(claim['payout'])}"
        )
    return pay(db, claim_id, claim["payout"], None)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, request: SignOffRequest, db: Database) -> Claim:
    """Sign off a held payout as a handler, which pays it and decides the claim."""
    claim = find_claim(db, claim_id)
    if claim["status"] != "waiting_for_sign_off":
        raise HTTPException(409, f"Claim {claim_id} is not waiting for sign-off")
    row = db.execute(
        "SELECT * FROM handlers WHERE handler_id = ?", (request.handler_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Handler {request.handler_id} not found")
    handler = Handler(**dict(row))
    if not handler.can_approve_over_limit:
        raise HTTPException(
            403,
            f"{handler.name} can't sign off payouts over {dollars(approval_limit(db))}",
        )
    move(db, claim_id, "waiting_for_sign_off", "decided", "is not waiting for sign-off")
    pay(db, claim_id, claim["payout"], handler.name)
    return to_claim(find_claim(db, claim_id))


@app.post("/api/runs", operation_id="start_run")
def start_run(request: StartRunRequest, db: Database) -> Run:
    """Start a run, first recovering any run that stopped partway and its claims."""
    db.execute("UPDATE runs SET status = 'stopped' WHERE status = 'running'")
    stuck = db.execute(
        "SELECT claim_id FROM claims WHERE status = 'in_progress' ORDER BY claim_id"
    ).fetchall()
    for row in stuck:
        fail(db, row["claim_id"], STOPPED_PARTWAY)
    row = db.execute(
        "INSERT INTO runs (started_at, cap, model, status)"
        " VALUES (?, ?, ?, 'running') RETURNING run_id",
        (now(), request.cap, request.model),
    ).fetchone()
    return find_run(db, row["run_id"])


@app.get("/api/runs/latest", operation_id="get_latest_run")
def get_latest_run(db: Database) -> Run:
    """Get the latest run, with its to-do list."""
    row = db.execute("SELECT MAX(run_id) FROM runs").fetchone()
    if row[0] is None:
        raise HTTPException(404, "No run yet")
    return find_run(db, row[0])


@app.post("/api/runs/{run_id}/todos", operation_id="write_todos")
def write_todos(run_id: int, request: TodosRequest, db: Database) -> Run:
    """Replace a running run's to-do list with a new one, in order."""
    if find_run(db, run_id).status != "running":
        raise HTTPException(409, f"Run {run_id} is not running")
    db.execute("DELETE FROM todos WHERE run_id = ?", (run_id,))
    db.executemany(
        "INSERT INTO todos VALUES (?, ?, ?, ?)",
        [
            (run_id, position, todo.content, todo.status)
            for position, todo in enumerate(request.todos)
        ],
    )
    return find_run(db, run_id)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, request: FinishRunRequest, db: Database) -> Run:
    """Finish a running run with a short summary for the handlers."""
    find_run(db, run_id)
    changed = db.execute(
        "UPDATE runs SET status = 'finished', summary = ?, finished_at = ?"
        " WHERE run_id = ? AND status = 'running'",
        (request.summary, now(), run_id),
    ).rowcount
    if not changed:
        raise HTTPException(409, f"Run {run_id} is not running")
    return find_run(db, run_id)


@app.get("/api/sections", operation_id="list_sections")
def list_sections(db: Database) -> list[SectionRef]:
    """List the sections of the policy wording and the claims manual."""
    return [SectionRef(**s.model_dump()) for s in all_sections(db)]


@app.get("/api/sections/{document}/{number}", operation_id="read_section")
def read_section(document: str, number: int, db: Database) -> Section:
    """Read one section of the policy wording or the claims manual."""
    for section in all_sections(db):
        if (section.document, section.number) == (document, number):
            return section
    raise HTTPException(404, f"Section {number} of the {document} not found")
