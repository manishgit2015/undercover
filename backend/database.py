"""The UnderCover database, seeded from the business data in data/.

It's Supabase's Postgres when DATABASE_URL is set, and a SQLite file otherwise.
The same tables and queries serve both.
"""

import json
import os
from functools import cache
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Connection,
    Double,
    Engine,
    ForeignKey,
    Integer,
    MetaData,
    NullPool,
    Table,
    Text,
    create_engine,
    delete,
    insert,
    inspect,
    make_url,
    select,
    table,
    text,
)
from sqlalchemy.schema import DropTable

from backend.models import ClaimRecord, Handler, Policy, PreviousClaim

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Supabase's own tables, and other projects' in the same database, are elsewhere.
SCHEMA = "undercover"
# Supabase allows 15 connections in all, shared with the agent (docs/specs/data.md).
MAX_CONNECTIONS = 4
# Reopen a connection after this long, before the pooler drops it as idle.
RECYCLE_SECONDS = 240
CONNECT_SECONDS = 10
# The tables LangGraph keeps the claim agent's progress in, next to ours.
CHECKPOINTS = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")
# Tables of ours that earlier versions had. The seed drops them.
RETIRED = ("todos",)

metadata = MetaData()

settings = Table(
    "settings",
    metadata,
    Column("payout_approval_limit", Double, nullable=False),
    Column("policy_wording", Text, nullable=False),
    Column("claims_manual", Text, nullable=False),
    Column("plans", JSON, nullable=False),
    Column("meal_allowance", Double, nullable=False),
)
handlers = Table(
    "handlers",
    metadata,
    Column("handler_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("role", Text, nullable=False),
    Column("can_approve_over_limit", Boolean, nullable=False),
)
customers = Table(
    "customers",
    metadata,
    Column("customer_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("record", JSON, nullable=False),
)
policies = Table(
    "policies",
    metadata,
    Column("policy_id", Text, primary_key=True),
    Column("record", JSON, nullable=False),
)
claims = Table(
    "claims",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("customer_id", ForeignKey(customers.c.customer_id), nullable=False),
    Column("record", JSON, nullable=False),
    Column("status", Text, nullable=False, server_default="waiting"),
    Column("thread_id", Text),
    Column("failures", Integer, nullable=False, server_default="0"),
    Column("failure", Text),
)
decisions = Table(
    "decisions",
    metadata,
    Column("claim_id", ForeignKey(claims.c.claim_id), primary_key=True),
    Column("decision", Text, nullable=False),
    Column("payout", Double, nullable=False),
    Column("section", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("decided_at", Text, nullable=False),
)
payments = Table(
    "payments",
    metadata,
    Column("claim_id", ForeignKey(claims.c.claim_id), primary_key=True),
    Column("amount", Double, nullable=False),
    Column("paid_at", Text, nullable=False),
)
sign_offs = Table(
    "sign_offs",
    metadata,
    Column("claim_id", ForeignKey(claims.c.claim_id), primary_key=True),
    Column("signed_off_by", Text, nullable=False),
    Column("signed_off_at", Text, nullable=False),
)
steps = Table(
    "steps",
    metadata,
    Column("step_id", Integer, primary_key=True),
    Column("claim_id", ForeignKey(claims.c.claim_id), nullable=False, index=True),
    Column("thread_id", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("content", Text, nullable=False),
    Column("created_at", Text, nullable=False),
)
runs = Table(
    "runs",
    metadata,
    Column("run_id", Integer, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("agents", Integer, nullable=False),
    Column("model", Text, nullable=False),
    Column("reasoning_effort", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("started_at", Text, nullable=False),
    Column("finished_at", Text),
)
run_claims = Table(
    "run_claims",
    metadata,
    Column("run_id", ForeignKey(runs.c.run_id), primary_key=True),
    Column("claim_id", ForeignKey(claims.c.claim_id), primary_key=True),
    Column("position", Integer, nullable=False),
)
# One row for each piece of work on a claim: a try, or the work that carries on after
# a stop or a sign-off. It has no run when a run didn't ask for it.
work = Table(
    "work",
    metadata,
    Column("work_id", Integer, primary_key=True),
    Column("claim_id", ForeignKey(claims.c.claim_id), nullable=False, index=True),
    Column("run_id", ForeignKey(runs.c.run_id), index=True),
    Column("thread_id", Text, nullable=False),
    Column("started_at", Text, nullable=False),
    Column("seconds", Double),
)
# Each model call, with the time its piece of work had taken by then, so that work
# that's killed keeps its time up to its last call.
model_calls = Table(
    "model_calls",
    metadata,
    Column("call_id", Integer, primary_key=True),
    Column("work_id", ForeignKey(work.c.work_id), nullable=False, index=True),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Double),
    Column("seconds", Double, nullable=False),
)

# A claim with its customer, decision, sign-off and payment.
claim_view = select(
    *claims.c["claim_id", "record", "status", "thread_id", "failures", "failure"],
    customers.c.name.label("customer_name"),
    *decisions.c["decision", "payout", "section", "reason", "decided_at"],
    *sign_offs.c["signed_off_by", "signed_off_at"],
    *payments.c["amount", "paid_at"],
).select_from(
    claims.join(customers)
    .outerjoin(decisions)
    .outerjoin(sign_offs, sign_offs.c.claim_id == claims.c.claim_id)
    .outerjoin(payments, payments.c.claim_id == claims.c.claim_id)
)


def database_path() -> Path:
    """Return the SQLite file from UNDERCOVER_DB, or undercover.db at the root."""
    return Path(os.getenv("UNDERCOVER_DB", str(ROOT / "undercover.db")))


@cache
def open_postgres(url: str) -> Engine:
    """The one small pool of connections to Supabase, over TLS."""
    return create_engine(
        make_url(url).set(drivername="postgresql+psycopg"),
        connect_args={
            "options": f"-c search_path={SCHEMA}",
            "sslmode": "require",
            "connect_timeout": CONNECT_SECONDS,
        },
        pool_size=MAX_CONNECTIONS,
        max_overflow=0,
        pool_recycle=RECYCLE_SECONDS,
    )


@cache
def open_sqlite(path: Path) -> Engine:
    """A SQLite file, opened for each request."""
    return create_engine(f"sqlite:///{path}", poolclass=NullPool)


def engine() -> Engine:
    """The database the settings name."""
    url = os.getenv("DATABASE_URL")
    return open_postgres(url) if url else open_sqlite(database_path())


def is_seeded() -> bool:
    """Whether the database holds UnderCover's tables."""
    return inspect(engine()).has_table(claims.name)


def load(name: str) -> Any:
    """Read one of the JSON files in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def read_records() -> dict[Table, list[dict[str, Any]]]:
    """Read data/ as rows for each table, and check that every record is whole."""
    company = load("company.json")
    rows = {
        settings: [
            {
                "payout_approval_limit": company["payout_approval_limit"],
                "policy_wording": (DATA / "policy_wording.md").read_text("utf-8"),
                "claims_manual": (DATA / "claims_manual.md").read_text("utf-8"),
                "plans": load("plans.json"),
                "meal_allowance": company["meal_allowance_without_receipts"]["amount"],
            }
        ],
        handlers: [Handler(**h).model_dump() for h in load("handlers.json")],
        customers: [
            {"customer_id": c["customer_id"], "name": c["name"], "record": c}
            for c in load("customers.json")
        ],
        policies: [
            {"policy_id": p["policy_id"], "record": p} for p in load("policies.json")
        ],
        claims: claim_rows(load("claims.json")),
    }
    for row in rows[customers]:
        for previous in row["record"]["previous_claims"]:
            PreviousClaim(**previous)
    for row in rows[policies]:
        Policy(**row["record"])
    return rows


def claim_rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Claims as rows, after checking that each record is whole."""
    return [
        {
            "claim_id": ClaimRecord(**record).claim_id,
            "customer_id": record["customer_id"],
            "record": record,
        }
        for record in records
    ]


def clear_checkpoints(db: Connection) -> None:
    """Forget the agent's saved progress. Its tables stay, because the agent may
    be running."""
    for name in inspect(db).get_table_names():
        if name in CHECKPOINTS:
            db.execute(delete(table(name)))


def seed(target: Engine) -> dict[str, int]:
    """Replace what the database holds with data/, and count what it holds. It's
    all or nothing, so a failure leaves the old records in place."""
    rows = read_records()
    with target.begin() as db:
        if target.dialect.name == "postgresql":
            db.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
        else:
            # Python's SQLite driver would otherwise commit each table's drop.
            db.exec_driver_sql("BEGIN IMMEDIATE")
        for name in RETIRED:
            db.execute(DropTable(Table(name, MetaData()), if_exists=True))
        metadata.drop_all(db)
        metadata.create_all(db)
        clear_checkpoints(db)
        for target_table, records in rows.items():
            db.execute(insert(target_table), records)
    return {t.name: len(rows[t]) for t in (claims, policies, customers, handlers)}
