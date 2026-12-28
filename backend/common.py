"""What the backend's operations share."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, HTTPException
from sqlalchemy import (
    ColumnElement,
    Connection,
    RowMapping,
    Table,
    cast,
    exists,
    insert,
    select,
)

from backend.database import (
    MAX_CONNECTIONS,
    claim_view,
    claims,
    engine,
    rounds,
    runs,
)

# The requests that can use the database at once, one for each connection.
turns = asyncio.Semaphore(MAX_CONNECTIONS)


async def turn() -> AsyncIterator[None]:
    """Wait for a connection to be free before taking one of the server's threads.
    If requests waited in the threads, a busy dispatch would fill them all, and the
    requests that hold the connections couldn't get a thread to finish on."""
    async with turns:
        yield


Turn = Annotated[None, Depends(turn, scope="function")]


def database(_: Turn) -> Iterator[Connection]:
    """Open the database for one request and commit if the request succeeds."""
    with engine().begin() as connection:
        yield connection


def statement(_: Turn) -> Iterator[Connection]:
    """Open the database for a request that only reads, or whose change is a single
    statement. With no transaction, each statement is one trip to the database."""
    with engine().connect() as connection:
        yield connection.execution_options(isolation_level="AUTOCOMMIT")


# With the function's scope, a change is saved before the response is sent and
# before any background task runs.
Database = Annotated[Connection, Depends(database, scope="function")]
Statement = Annotated[Connection, Depends(statement, scope="function")]


def now() -> str:
    """Return the current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def dollars(amount: float) -> str:
    """Format an amount like $1,250.00."""
    return f"${amount:,.2f}"


def find_claim(db: Connection, claim_id: str) -> RowMapping:
    """Return one claim's row, or raise a 404."""
    query = claim_view.where(claims.c.claim_id == claim_id)
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"Claim {claim_id} not found")
    return row


# A copy whose round was stopped, or whose evaluation has ended, is never worked again.
# It's part of each change to a claim, so a stop takes effect at once and costs no
# extra trip to the database.
STILL_WORKED = ~exists().where(
    runs.c.run_id == claims.c.run_id,
    runs.c.round_id.is_not(None),
    runs.c.status != "running",
)


def refuse_change(db: Connection, claim_id: str, reason: str) -> HTTPException:
    """Why a claim can't be changed: its round has ended, or the reason given."""
    ended = select(rounds.c.round_id).join(runs, runs.c.round_id == rounds.c.round_id)
    ended = ended.join(claims, claims.c.run_id == runs.c.run_id)
    query = ended.where(claims.c.claim_id == claim_id, runs.c.status != "running")
    round_id = db.execute(query).scalar_one_or_none()
    if round_id is not None:
        reason = f"is a copy, and its evaluation in round {round_id} has ended"
    return HTTPException(409, f"Claim {claim_id} {reason}")


# The ids a new row can share with the row it belongs to.
SHARED_IDS = ("claim_id", "thread_id", "work_id", "round_id")


def add(
    db: Connection, target: Table, found: ColumnElement[bool], shared: Table, **new: Any
) -> RowMapping | None:
    """Insert a row in a single statement, with the ids it shares with the row that's
    found in another table. Return nothing when that row isn't there."""
    ids = [c for c in shared.c if c.name in SHARED_IDS]
    values = [cast(value, target.c[name].type) for name, value in new.items()]
    row = insert(target).from_select(
        [*(c.name for c in ids if c.name in target.c), *new],
        select(*(c for c in ids if c.name in target.c), *values).where(found),
    )
    return db.execute(row.returning(target)).mappings().one_or_none()


def add_to_claim(
    db: Connection, claim_id: str, target: Table, **new: Any
) -> RowMapping:
    """Insert a row about a claim that has been started, with its thread, or raise a
    404 or a 409."""
    found = (claims.c.claim_id == claim_id) & STILL_WORKED
    row = add(db, target, found & claims.c.thread_id.is_not(None), claims, **new)
    if row is None:
        find_claim(db, claim_id)
        raise refuse_change(db, claim_id, "has not been started")
    return row
