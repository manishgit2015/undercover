"""The UnderCover database: its tables, and how to open it.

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
    Double,
    Engine,
    ForeignKey,
    Integer,
    MetaData,
    NullPool,
    Table,
    Text,
    create_engine,
    inspect,
    make_url,
    select,
)

from backend.models import ClaimRecord

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Supabase's own tables, and other projects' in the same database, are elsewhere.
SCHEMA = "undercover"
# Supabase allows 15 connections in all, shared with the agent (docs/specs/data.md).
MAX_CONNECTIONS = 4
# Reopen a connection after this long, before the pooler drops it as idle.
RECYCLE_SECONDS = 240
CONNECT_SECONDS = 10

metadata = MetaData()

settings = Table(
    "settings",
    metadata,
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
    Column("email", Text, nullable=False, unique=True),
    Column("can_approve_over_limit", Boolean, nullable=False),
)
# One row for each change, so the newest is in force and a round can keep its own.
platform_settings = Table(
    "platform_settings",
    metadata,
    Column("settings_id", Integer, primary_key=True),
    Column("payout_approval_limit", Double, nullable=False),
    Column("objectives", JSON, nullable=False),
    Column("noise", JSON, nullable=False),
    Column("tolerance", JSON, nullable=False),
    Column("spending_limit", Double, nullable=False),
    Column("agents", Integer, nullable=False),
    # Both are empty for the settings we started with.
    Column("handler_id", ForeignKey(handlers.c.handler_id)),
    Column("changed_at", Text),
)
# The claim agent's instructions, model and reasoning effort, in versions.
configurations = Table(
    "configurations",
    metadata,
    Column("version", Integer, primary_key=True),
    Column("instructions", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("reasoning_effort", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("based_on", ForeignKey("configurations.version")),
    # The round that proposed it, which isn't a foreign key because a round has one
    # to the version it started from.
    Column("round_id", Integer),
    Column("approver_id", ForeignKey(handlers.c.handler_id)),
    Column("approved_at", Text),
    # Empty until our rule decides.
    Column("kept", Boolean),
)
# The improver's recipe, in versions. The newest is the one in use.
recipes = Table(
    "recipes",
    metadata,
    Column("version", Integer, primary_key=True),
    Column("recipe", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("round_id", Integer),
    Column("approver_id", ForeignKey(handlers.c.handler_id)),
    Column("approved_at", Text),
)
# The improver's rounds, each with the settings and the recipe it works to.
rounds = Table(
    "rounds",
    metadata,
    Column("round_id", Integer, primary_key=True),
    Column("stage", Text, nullable=False),
    # True until the round ends, then empty, so the database allows one open round.
    Column("open", Boolean, unique=True),
    Column("thread_id", Text, nullable=False),
    Column("settings_id", ForeignKey(platform_settings.c.settings_id), nullable=False),
    Column("recipe_version", ForeignKey(recipes.c.version), nullable=False),
    Column("started_from", ForeignKey(configurations.c.version), nullable=False),
    # How many evaluations its present stage runs.
    Column("planned", Integer, nullable=False, server_default="0"),
    # The held-out scores of the version it started from and the one it tried.
    Column("before", JSON),
    Column("after", JSON),
    Column("kept", Boolean),
    Column("why", Text),
    Column("starter_id", ForeignKey(handlers.c.handler_id), nullable=False),
    Column("started_at", Text, nullable=False),
    Column("stopper_id", ForeignKey(handlers.c.handler_id)),
    Column("ended_at", Text),
    # Why it was stopped.
    Column("ended_why", Text),
)
# What the improver proposed, and what a handler decided about it.
proposals = Table(
    "proposals",
    metadata,
    Column("proposal_id", Integer, primary_key=True),
    Column("round_id", ForeignKey(rounds.c.round_id), nullable=False, index=True),
    Column("kind", Text, nullable=False),
    # The new configuration, or the new recipe.
    Column("content", JSON, nullable=False),
    Column("reason", Text, nullable=False),
    Column("proposed_at", Text, nullable=False),
    # Empty until a handler decides.
    Column("approved", Boolean),
    Column("handler_id", ForeignKey(handlers.c.handler_id)),
    Column("decided_at", Text),
    Column("rejection", Text),
)
improver_calls = Table(
    "improver_calls",
    metadata,
    Column("call_id", Integer, primary_key=True),
    Column("round_id", ForeignKey(rounds.c.round_id), nullable=False, index=True),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Double),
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
    # Both are empty for the queue's claims. An evaluation works copies, each with
    # the evaluation it belongs to and the claim it was copied from.
    Column("run_id", ForeignKey("runs.run_id"), index=True),
    Column("source_id", Text),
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
    Column("handler_id", ForeignKey(handlers.c.handler_id), nullable=False),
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
    # The version its claim agents used, with its model and effort as they were.
    Column("version", ForeignKey(configurations.c.version), nullable=False),
    Column("model", Text, nullable=False),
    Column("reasoning_effort", Text, nullable=False),
    # Which labelled claims an evaluation works, and whether it's only the tiny five.
    Column("claim_set", Text),
    Column("tiny", Boolean),
    # The round that asked for an evaluation, or none.
    Column("round_id", ForeignKey("rounds.round_id"), index=True),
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
    claims.c.run_id,
    customers.c.name.label("customer_name"),
    *decisions.c["decision", "payout", "section", "reason", "decided_at"],
    handlers.c.name.label("signed_off_by"),
    sign_offs.c.signed_off_at,
    *payments.c["amount", "paid_at"],
).select_from(
    claims.join(customers)
    .outerjoin(decisions)
    .outerjoin(sign_offs, sign_offs.c.claim_id == claims.c.claim_id)
    .outerjoin(handlers, handlers.c.handler_id == sign_offs.c.handler_id)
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
