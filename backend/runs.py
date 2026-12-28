"""Dispatches: the runs that work the queue with several claim agents at once."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy import Connection, RowMapping, func, insert, select, update

from backend import agent_service
from backend.auth import SignedIn
from backend.common import Database, Statement, now
from backend.configurations import current_version, find_version
from backend.database import (
    claim_view,
    claims,
    customers,
    decisions,
    model_calls,
    run_claims,
    runs,
    work,
)
from backend.models import (
    LARGEST_ID,
    Dispatch,
    HeldPayout,
    Run,
    RunClaim,
    RunClaimsRequest,
    RunSummary,
    StartDispatchRequest,
)

router = APIRouter(prefix="/api")
RunId = Annotated[int, Path(ge=1, le=LARGEST_ID)]

# What each piece of work cost, and how long it took. Work that was killed has its
# time up to its last model call.
pieces = (
    select(
        *work.c["work_id", "run_id", "claim_id"],
        func.sum(model_calls.c.cost).label("cost"),
        func.sum(model_calls.c.input_tokens + model_calls.c.output_tokens).label(
            "tokens"
        ),
        func.coalesce(work.c.seconds, func.max(model_calls.c.seconds), 0.0).label(
            "seconds"
        ),
    )
    .select_from(work.outerjoin(model_calls))
    .group_by(work.c.work_id)
    .subquery()
)
# The same for each claim of each run, over every try.
usage = (
    select(
        *pieces.c["run_id", "claim_id"],
        func.sum(pieces.c.cost).label("cost"),
        func.sum(pieces.c.tokens).label("tokens"),
        func.sum(pieces.c.seconds).label("seconds"),
    )
    .group_by(pieces.c.run_id, pieces.c.claim_id)
    .subquery()
)
# A run's claims in order, each with its decision, cost and time.
run_claim_view = (
    claim_view.with_only_columns(
        *claims.c["claim_id", "status", "failures"],
        customers.c.name.label("customer_name"),
        *decisions.c["decision", "payout"],
        run_claims.c.run_id,
        *usage.c["cost", "tokens", "seconds"],
    )
    .join(run_claims, run_claims.c.claim_id == claims.c.claim_id)
    .outerjoin(
        usage,
        (usage.c.run_id == run_claims.c.run_id)
        & (usage.c.claim_id == run_claims.c.claim_id),
    )
    .order_by(run_claims.c.run_id, run_claims.c.position)
)


def find_run(db: Connection, run_id: int) -> RowMapping:
    """Return one run's row, or raise a 404."""
    row = db.execute(select(runs).where(runs.c.run_id == run_id)).mappings().first()
    if row is None:
        raise HTTPException(404, f"Run {run_id} not found")
    return row


def seconds_between(started_at: str, finished_at: str) -> float:
    """How long a run took."""
    started = datetime.fromisoformat(started_at)
    return (datetime.fromisoformat(finished_at) - started).total_seconds()


def to_run(row: RowMapping) -> Run:
    """Build a run from its row, with how long it took once it has finished."""
    finished = row["status"] == "finished"
    seconds = (
        seconds_between(row["started_at"], row["finished_at"]) if finished else None
    )
    return Run(**row, seconds=seconds)


def claims_of(db: Connection, run_id: int) -> list[RowMapping]:
    """A run's claims in order, each with its decision, cost and time."""
    query = run_claim_view.where(run_claims.c.run_id == run_id)
    return list(db.execute(query).mappings())


def summarize(rows: list[RowMapping]) -> RunSummary:
    """Say what became of a run's claims, from our records alone."""

    def decided(decision: str) -> int:
        return sum(row["decision"] == decision for row in rows)

    def undecided(status: str) -> list[str]:
        return [
            row["claim_id"]
            for row in rows
            if row["decision"] is None and row["status"] == status
        ]

    return RunSummary(
        approved=decided("approve"),
        declined=decided("decline"),
        referred=decided("refer"),
        waiting_for_sign_off=[
            HeldPayout(claim_id=row["claim_id"], payout=row["payout"])
            for row in rows
            if row["status"] == "waiting_for_sign_off"
        ],
        left_for_handler=undecided("left_for_handler"),
        in_progress=undecided("in_progress"),
        waiting=undecided("waiting"),
    )


def total(rows: list[RowMapping], name: str) -> float | None:
    """Add up what's known over a run's claims, or nothing when none is known."""
    known = [row[name] for row in rows if row[name] is not None]
    return sum(known) if known else None


def create_run(db: Connection, **values: object) -> RowMapping:
    """Record a new run, first marking any run that stopped partway. The agent's
    service works one run at a time, so an earlier one can't still be going."""
    stop_running(db)
    used = find_version(db, current_version(db))
    run = insert(runs).values(
        {name: used[name] for name in ("version", "model", "reasoning_effort")}
    )
    run = run.values(started_at=now(), status="running", **values)
    return db.execute(run.returning(runs)).mappings().one()


def stop_running(db: Connection) -> list[Run]:
    """Mark every run that's still running as stopped."""
    running = update(runs).where(runs.c.status == "running").values(status="stopped")
    return [to_run(row) for row in db.execute(running.returning(runs)).mappings()]


@router.post("/dispatches/start", status_code=202, operation_id="start_dispatch")
def start_dispatch(_: SignedIn, request: StartDispatchRequest) -> StartDispatchRequest:
    """Ask the agent to work the queue, with up to this many claim agents at once."""
    agent_service.start("/dispatches", request.model_dump())
    return request


@router.post("/dispatches", operation_id="create_dispatch")
def create_dispatch(request: StartDispatchRequest, db: Database) -> Run:
    """Create a dispatch, which works with the current configuration."""
    return to_run(create_run(db, kind="dispatch", **request.model_dump()))


@router.get("/dispatches/latest", operation_id="get_latest_dispatch")
def get_latest_dispatch(db: Statement) -> Dispatch:
    """Get the latest dispatch: its claims, its cost and what became of them."""
    query = select(runs).where(runs.c.kind == "dispatch").order_by(runs.c.run_id.desc())
    row = db.execute(query.limit(1)).mappings().first()
    if row is None:
        raise HTTPException(404, "No dispatch yet")
    found = claims_of(db, row["run_id"])
    return Dispatch(
        **to_run(row).model_dump(),
        claims=[RunClaim(**claim) for claim in found],
        cost=total(found, "cost"),
        summary=summarize(found),
    )


@router.post("/runs/stop", operation_id="stop_runs")
def stop_runs(db: Statement) -> list[Run]:
    """Mark any run still running as stopped, as the agent's service starts."""
    return stop_running(db)


@router.post("/runs/{run_id}/claims", operation_id="record_run_claims")
def record_run_claims(run_id: RunId, request: RunClaimsRequest, db: Database) -> Run:
    """Record the claims that a running run will work, in order, once."""
    # Writing to the run's row first makes a second request wait here for this one.
    # It then finds the claims that this one recorded.
    running = db.execute(
        update(runs)
        .where(runs.c.run_id == run_id, runs.c.status == "running")
        .values(status="running")
    )
    run = find_run(db, run_id)
    wanted = select(claims.c.claim_id).where(claims.c.claim_id.in_(request.claim_ids))
    unknown = set(request.claim_ids) - set(db.execute(wanted).scalars())
    if unknown:
        raise HTTPException(404, f"Claim {min(unknown)} not found")
    if not running.rowcount:
        raise HTTPException(409, f"Run {run_id} is not running")
    recorded = select(run_claims.c.claim_id).where(run_claims.c.run_id == run_id)
    listed = db.execute(recorded.order_by(run_claims.c.position)).scalars().all()
    if listed == request.claim_ids:
        return to_run(run)
    if listed:
        raise HTTPException(409, f"Run {run_id} already has its claims")
    if len(set(request.claim_ids)) < len(request.claim_ids):
        raise HTTPException(422, "Each claim can be in a run once")
    rows = [
        {"run_id": run_id, "position": position, "claim_id": claim_id}
        for position, claim_id in enumerate(request.claim_ids)
    ]
    if rows:
        db.execute(insert(run_claims), rows)
    return to_run(run)


@router.post("/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: RunId, db: Statement) -> Run:
    """Finish a running run."""
    row = db.execute(
        update(runs)
        .where(runs.c.run_id == run_id, runs.c.status == "running")
        .values(status="finished", finished_at=now())
        .returning(runs)
    )
    finished = row.mappings().one_or_none()
    if finished is None:
        find_run(db, run_id)
        raise HTTPException(409, f"Run {run_id} is not running")
    return to_run(finished)
