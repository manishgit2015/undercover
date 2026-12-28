"""Rebuild the database from data/.

`npm run seed` rebuilds the one in .env, and `uv run -m backend.seed` the SQLite file.
"""

from pathlib import Path
from typing import Any

from sqlalchemy import (
    Connection,
    Engine,
    MetaData,
    Table,
    delete,
    insert,
    inspect,
    table,
    text,
)
from sqlalchemy.schema import DropTable

from backend.configurations import first_versions
from backend.database import (
    DATA,
    SCHEMA,
    claim_rows,
    claims,
    customers,
    engine,
    handlers,
    load,
    metadata,
    platform_settings,
    policies,
    settings,
)
from backend.evaluations import answer_rows
from backend.models import HandlerRecord, Policy, PreviousClaim
from backend.platform_settings import first_settings

# The tables LangGraph keeps the claim agent's progress in, next to ours.
CHECKPOINTS = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")
# Tables of ours that earlier versions had. The seed drops them.
RETIRED = ("todos",)


def read_records() -> dict[Table, list[dict[str, Any]]]:
    """Read data/ as rows for each table, and check that every record is whole."""
    company = load("company.json")
    rows = {
        settings: [
            {
                "policy_wording": (DATA / "policy_wording.md").read_text("utf-8"),
                "claims_manual": (DATA / "claims_manual.md").read_text("utf-8"),
                "plans": load("plans.json"),
                "meal_allowance": company["meal_allowance_without_receipts"]["amount"],
            }
        ],
        handlers: [HandlerRecord(**h).model_dump() for h in load("handlers.json")],
        platform_settings: [first_settings(company["payout_approval_limit"])],
        **first_versions(),
        customers: [
            {"customer_id": c["customer_id"], "name": c["name"], "record": c}
            for c in load("customers.json")
        ],
        policies: [
            {"policy_id": p["policy_id"], "record": p} for p in load("policies.json")
        ],
        claims: claim_rows(load("claims.json")),
        **answer_rows(),
    }
    for row in rows[customers]:
        for previous in row["record"]["previous_claims"]:
            PreviousClaim(**previous)
    for row in rows[policies]:
        Policy(**row["record"])
    return rows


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


def main() -> None:
    """Rebuild the database and say what it holds."""
    target = engine()
    counts = seed(target)
    on_sqlite = target.dialect.name == "sqlite"
    name = Path(str(target.url.database)).name if on_sqlite else "Supabase"
    print(
        f"Seeded {counts['claims']} claims, {counts['policies']} policies, "
        f"{counts['customers']} customers and {counts['handlers']} handlers "
        f"into {name}"
    )


if __name__ == "__main__":
    main()
