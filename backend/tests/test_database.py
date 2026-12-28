"""The store: one set of tables for SQLite and Postgres, seeded all or nothing."""

import asyncio
import time

import httpx
import pytest
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import QueuePool, create_engine, event, select, update
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from backend import common, seed
from backend import database as store
from backend.main import Database, app


def on_postgres(statement) -> str:
    return str(statement.compile(dialect=postgresql.dialect()))


def test_the_tables_are_the_same_on_postgres():
    tables = {t.name: on_postgres(CreateTable(t)) for t in store.metadata.sorted_tables}
    assert "payout DOUBLE PRECISION" in tables["decisions"]
    assert "amount DOUBLE PRECISION" in tables["payments"]
    assert "payout_approval_limit DOUBLE PRECISION" in tables["platform_settings"]
    assert "step_id SERIAL" in tables["steps"]
    assert "LEFT OUTER JOIN payments" in on_postgres(store.claim_view)


def test_supabase_gets_a_small_pool_over_tls_in_our_schema(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        store, "create_engine", lambda url, **options: seen.update(options, url=url)
    )
    store.open_postgres.__wrapped__("postgresql://user:secret@127.0.0.1:9/postgres")
    assert seen["url"].drivername == "postgresql+psycopg"
    assert seen["connect_args"] == {
        "options": "-c search_path=undercover",
        "sslmode": "require",
        "connect_timeout": 10,
    }
    assert seen["pool_size"] + seen["max_overflow"] == 4


def test_more_requests_at_once_than_threads_all_finish(database, monkeypatch):
    """The server has 40 threads and 4 connections. Requests that waited for a
    connection in a thread once left none for the requests holding them."""
    pool = create_engine(
        f"sqlite:///{database}",
        poolclass=QueuePool,
        pool_size=store.MAX_CONNECTIONS,
        max_overflow=0,
        pool_timeout=2,
        connect_args={"check_same_thread": False},
    )
    event.listen(pool, "before_cursor_execute", lambda *_: time.sleep(0.005))
    monkeypatch.setattr(common, "engine", lambda: pool)

    async def ask() -> list[httpx.Response]:
        transport = httpx.ASGITransport(app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://x") as c:
            reads = [c.get("/api/claims/CLM-1001") for _ in range(60)]
            path = "/api/claims/CLM-1001/start"
            starts = [c.post(path, json={"thread_id": f"t{n}"}) for n in range(60)]
            return await asyncio.gather(*reads, *starts)

    codes = [response.status_code for response in asyncio.run(ask())]
    pool.dispose()
    assert codes[:60] == [200] * 60
    assert sorted(codes[60:]) == [200] + [409] * 59


def test_an_empty_database_url_means_sqlite(monkeypatch, database):
    monkeypatch.setenv("DATABASE_URL", "")
    assert store.engine().url.database == str(database)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret@127.0.0.1:9/postgres")
    assert store.engine().dialect.name == "postgresql"


def test_a_change_is_saved_before_its_background_task_runs(database):
    app = FastAPI()
    seen = []

    def look():
        with store.engine().connect() as db:
            query = select(store.claims.c.failure).limit(1)
            seen.append(db.execute(query).scalar_one())

    @app.post("/change")
    def change(db: Database, tasks: BackgroundTasks) -> None:
        db.execute(update(store.claims).values(failure="Changed"))
        tasks.add_task(look)

    assert TestClient(app).post("/change").status_code == 200
    assert seen == ["Changed"]


@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("claims.json", "story"),
        ("policies.json", "plan"),
        ("customers.json", "previous_claims"),
        ("handlers.json", "role"),
    ],
)
def test_a_record_with_a_missing_field_leaves_the_old_records(
    client, monkeypatch, name, field
):
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "t-1"})
    original = store.load

    def load(file):
        records = original(file)
        if file == name:
            del records[-1][field]
        return records

    monkeypatch.setattr(seed, "load", load)
    with pytest.raises((ValidationError, KeyError)):
        seed.seed(store.engine())
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"


def test_a_seed_that_fails_partway_leaves_the_old_records(client, monkeypatch):
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "t-1"})
    rows = seed.read_records()
    rows[store.claims].append(rows[store.claims][0])
    monkeypatch.setattr(seed, "read_records", lambda: rows)
    with pytest.raises(Exception, match="UNIQUE"):
        seed.seed(store.engine())
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"
