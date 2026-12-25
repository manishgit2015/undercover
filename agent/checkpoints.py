"""Where the claim agent's progress is saved: next to UnderCover's records on
Supabase, or in this process's memory when DATABASE_URL isn't set."""

import atexit
import os
from functools import cache

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

SCHEMA = "undercover"
# Supabase allows 15 connections in all (docs/specs/data.md). An idle one is
# closed after this many seconds, before the pooler drops it.
MAX_CONNECTIONS = 2
IDLE_SECONDS = 240
CONNECT_SECONDS = 10

memory = InMemorySaver()


@cache
def on_supabase(url: str) -> BaseCheckpointSaver:
    """Open the one small pool of connections to Supabase, over TLS."""
    pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
        url,
        kwargs={
            "options": f"-c search_path={SCHEMA}",
            "sslmode": "require",
            "connect_timeout": CONNECT_SECONDS,
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
        min_size=0,
        max_size=MAX_CONNECTIONS,
        max_idle=IDLE_SECONDS,
        open=True,
    )
    atexit.register(pool.close)
    saver = PostgresSaver(pool)
    saver.setup()
    return saver


def checkpointer() -> BaseCheckpointSaver:
    """Where to save progress, by the settings."""
    url = os.getenv("DATABASE_URL")
    return on_supabase(url) if url else memory
