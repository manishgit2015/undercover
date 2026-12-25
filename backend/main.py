"""The UnderCover backend."""

import re
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import (
    Connection,
    RowMapping,
    case,
    delete,
    func,
    insert,
    select,
    update,
)

from backend.database import (
    claim_view,
    claims,
    customers,
    decisions,
    engine,
    handlers,
    is_seeded,
    payments,
    policies,
    runs,
    seed,
    settings,
    steps,
    todos,
)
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
    """Seed the database on startup if it's empty."""
    if not is_seeded():
        seed(engine())
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def database() -> Iterator[Connection]:
    """Open the database for one request and commit if the request succeeds."""
    with engine().begin() as connection:
        yield connection


def reader() -> Iterator[Connection]:
    """Open the database for a request that only reads. With no transaction, each
    read is one trip to the database."""
    with engine().connect() as connection:
        yield connection.execution_options(isolation_level="AUTOCOMMIT")


# With the function's scope, a change is saved before the response is sent and
# before any background task runs.
Database = Annotated[Connection, Depends(database, scope="function")]
Reader = Annotated[Connection, Depends(reader, scope="function")]


def now() -> str:
    """Return the current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def dollars(amount: float) -> str:
    """Format an amount like $1,250.00."""
    return f"${amount:,.2f}"


def approval_limit(db: Connection) -> float:
    """Return the largest payout that can be paid without a handler's sign-off."""
    return db.execute(select(settings.c.payout_approval_limit)).scalar_one()


def find_claim(db: Connection, claim_id: str) -> RowMapping:
    """Return one claim's row, or raise a 404."""
    query = claim_view.where(claims.c.claim_id == claim_id)
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"Claim {claim_id} not found")
    return row


def to_summary(row: RowMapping) -> ClaimSummary:
    """Build a claim's line in the queue from its row."""
    return ClaimSummary(
        **row["record"]
        | {
            "status": row["status"],
            "customer_name": row["customer_name"],
            "decision": row["decision"],
            "payout": row["payout"],
        }
    )


def to_claim(row: RowMapping) -> Claim:
    """Build a claim in full, with its decision and payment, from its row."""
    decision = None
    if row["decision"] is not None:
        decision = Decision(**{field: row[field] for field in Decision.model_fields})
    payment = None
    if row["paid_at"] is not None:
        payment = Payment(**{field: row[field] for field in Payment.model_fields})
    return Claim(
        **row["record"]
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


def move(db: Connection, claim_id: str, old: str, new: str, refusal: str) -> None:
    """Move a claim between states, or raise a 409 if another request moved it first."""
    changed = db.execute(
        update(claims)
        .where(claims.c.claim_id == claim_id, claims.c.status == old)
        .values(status=new)
    ).rowcount
    if not changed:
        raise HTTPException(409, f"Claim {claim_id} {refusal}")


def set_thread(db: Connection, claim_id: str, thread_id: str | None) -> None:
    """Record the agent's thread on a claim, or clear it."""
    db.execute(
        update(claims).where(claims.c.claim_id == claim_id).values(thread_id=thread_id)
    )


def pay(
    db: Connection, claim_id: str, amount: float, signed_off_by: str | None
) -> Payment:
    """Record a payment on a claim, or raise a 409 if it has already been paid."""
    # An update that changes nothing locks the claim, so a second payment waits
    # here and then finds the first.
    db.execute(
        update(claims)
        .where(claims.c.claim_id == claim_id)
        .values(status=claims.c.status)
    )
    paid = db.execute(select(payments).where(payments.c.claim_id == claim_id)).first()
    if paid:
        raise HTTPException(409, f"Claim {claim_id} has already been paid")
    payment = Payment(amount=amount, paid_at=now(), signed_off_by=signed_off_by)
    db.execute(insert(payments).values(claim_id=claim_id, **payment.model_dump()))
    return payment


def fail(db: Connection, claim_id: str, reason: str) -> None:
    """Count a failure on a claim in progress, returning it to the queue or, on
    its last allowed failure, leaving it for a handler."""
    failures = claims.c.failures + 1
    changed = db.execute(
        update(claims)
        .where(claims.c.claim_id == claim_id, claims.c.status == "in_progress")
        .values(
            status=case(
                (failures >= MAX_FAILURES, "left_for_handler"), else_="waiting"
            ),
            failures=failures,
            failure=reason,
            thread_id=None,
        )
    ).rowcount
    if not changed:
        raise HTTPException(409, f"Claim {claim_id} is not in progress")


def find_run(db: Connection, run_id: int) -> Run:
    """Return one run with its to-do list, or raise a 404."""
    row = db.execute(select(runs).where(runs.c.run_id == run_id)).mappings().first()
    if row is None:
        raise HTTPException(404, f"Run {run_id} not found")
    items = db.execute(
        select(*todos.c["content", "status"])
        .where(todos.c.run_id == run_id)
        .order_by(todos.c.position)
    ).mappings()
    return Run(**row, todos=[Todo(**item) for item in items])


def sections(document: str, text: str) -> list[Section]:
    """Split a document into its numbered sections, such as "## 9. Repeat claims"."""
    parts = re.split(r"^## (\d+)\. (.+)$", text, flags=re.MULTILINE)
    return [
        Section(document=document, number=int(number), title=title, text=body.strip())
        for number, title, body in zip(
            parts[1::3], parts[2::3], parts[3::3], strict=True
        )
    ]


def all_sections(db: Connection) -> list[Section]:
    """Every section of the policy wording, then of the claims manual."""
    documents = db.execute(select(*settings.c[*DOCUMENTS.values()])).one()
    return [
        section
        for document, content in zip(DOCUMENTS, documents, strict=True)
        for section in sections(document, content)
    ]


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Reader) -> list[ClaimSummary]:
    """List every claim in the queue, in id order."""
    rows = db.execute(claim_view.order_by(claims.c.claim_id)).mappings()
    return [to_summary(row) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, db: Reader) -> Claim:
    """Get one claim in full: the story, the items claimed and the documents."""
    return to_claim(find_claim(db, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Reader) -> Policy:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    query = select(policies.c.record).where(policies.c.policy_id == policy_id)
    record = db.execute(query).scalar_one_or_none()
    if record is None:
        raise HTTPException(404, f"Policy {policy_id} not found")
    return Policy(**record)


@app.get("/api/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, db: Reader) -> list[PreviousClaim]:
    """Get a customer's earlier claims, with the outcome and the amount paid."""
    query = select(customers.c.record).where(customers.c.customer_id == customer_id)
    record = db.execute(query).scalar_one_or_none()
    if record is None:
        raise HTTPException(404, f"Customer {customer_id} not found")
    return [PreviousClaim(**claim) for claim in record["previous_claims"]]


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions for running the queue and for working a claim."""
    return Instructions(
        queue=(INSTRUCTIONS / "queue.md").read_text(encoding="utf-8"),
        claim=(INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
    )


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(db: Reader) -> list[Handler]:
    """List the claims handlers."""
    rows = db.execute(select(handlers).order_by(handlers.c.handler_id)).mappings()
    return [Handler(**row) for row in rows]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, request: StartRequest, db: Database) -> Claim:
    """Start work on a waiting claim, which moves it to in progress."""
    find_claim(db, claim_id)
    move(db, claim_id, "waiting", "in_progress", "is not waiting")
    set_thread(db, claim_id, request.thread_id)
    return to_claim(find_claim(db, claim_id))


@app.post("/api/claims/{claim_id}/return", operation_id="return_claim")
def return_claim(claim_id: str, db: Database) -> Claim:
    """Return a claim stuck in progress to the queue, keeping its steps."""
    find_claim(db, claim_id)
    move(db, claim_id, "in_progress", "waiting", "is not in progress")
    set_thread(db, claim_id, None)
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
    step = insert(steps).values(
        claim_id=claim_id, thread_id=thread_id, created_at=now(), **request.model_dump()
    )
    return Step(**db.execute(step.returning(steps)).mappings().one())


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, db: Reader) -> list[Step]:
    """List the steps of the agent's work on a claim, in order."""
    find_claim(db, claim_id)
    query = select(steps).where(steps.c.claim_id == claim_id).order_by(steps.c.step_id)
    return [Step(**row) for row in db.execute(query).mappings()]


@app.post("/api/claims/{claim_id}/payout", operation_id="calculate_payout")
def calculate_payout(claim_id: str, request: PayoutRequest, db: Reader) -> Payout:
    """Work out the payout on an approved claim with UnderCover's payout rules."""
    claim = to_claim(find_claim(db, claim_id))
    amounts = settings.c["plans", "meal_allowance", "payout_approval_limit"]
    terms = Terms(*db.execute(select(*amounts)).one())
    return work_out_payout(request, get_policy(claim.policy_id, db), terms)


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, request: DecisionRequest, db: Database) -> Claim:
    """Record the decision on a claim; an approval over the limit waits for sign-off."""
    find_claim(db, claim_id)
    payout = round(request.payout, 2)
    held = request.decision == "approve" and payout > approval_limit(db)
    status = "waiting_for_sign_off" if held else "decided"
    move(db, claim_id, "in_progress", status, "is not in progress")
    values = request.model_dump() | {"payout": payout, "decided_at": now()}
    db.execute(insert(decisions).values(claim_id=claim_id, **values))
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
    query = select(handlers).where(handlers.c.handler_id == request.handler_id)
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"Handler {request.handler_id} not found")
    handler = Handler(**row)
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
    db.execute(update(runs).where(runs.c.status == "running").values(status="stopped"))
    in_progress = select(claims.c.claim_id).where(claims.c.status == "in_progress")
    for claim_id in db.execute(in_progress.order_by(claims.c.claim_id)).scalars().all():
        fail(db, claim_id, STOPPED_PARTWAY)
    run = insert(runs).values(
        started_at=now(), status="running", **request.model_dump()
    )
    return find_run(db, db.execute(run.returning(runs.c.run_id)).scalar_one())


@app.get("/api/runs/latest", operation_id="get_latest_run")
def get_latest_run(db: Reader) -> Run:
    """Get the latest run, with its to-do list."""
    latest = db.execute(select(func.max(runs.c.run_id))).scalar()
    if latest is None:
        raise HTTPException(404, "No run yet")
    return find_run(db, latest)


@app.post("/api/runs/{run_id}/todos", operation_id="write_todos")
def write_todos(run_id: int, request: TodosRequest, db: Database) -> Run:
    """Replace a running run's to-do list with a new one, in order."""
    if find_run(db, run_id).status != "running":
        raise HTTPException(409, f"Run {run_id} is not running")
    db.execute(delete(todos).where(todos.c.run_id == run_id))
    items = [
        {"run_id": run_id, "position": position, **todo.model_dump()}
        for position, todo in enumerate(request.todos)
    ]
    if items:
        db.execute(insert(todos), items)
    return find_run(db, run_id)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, request: FinishRunRequest, db: Database) -> Run:
    """Finish a running run with a short summary for the handlers."""
    find_run(db, run_id)
    changed = db.execute(
        update(runs)
        .where(runs.c.run_id == run_id, runs.c.status == "running")
        .values(status="finished", summary=request.summary, finished_at=now())
    ).rowcount
    if not changed:
        raise HTTPException(409, f"Run {run_id} is not running")
    return find_run(db, run_id)


@app.get("/api/sections", operation_id="list_sections")
def list_sections(db: Reader) -> list[SectionRef]:
    """List the sections of the policy wording and the claims manual."""
    return [SectionRef(**s.model_dump()) for s in all_sections(db)]


@app.get("/api/sections/{document}/{number}", operation_id="read_section")
def read_section(document: str, number: int, db: Reader) -> Section:
    """Read one section of the policy wording or the claims manual."""
    for section in all_sections(db):
        if (section.document, section.number) == (document, number):
            return section
    raise HTTPException(404, f"Section {number} of the {document} not found")
