"""Where the claim agent's progress is saved: next to UnderCover's records on
Supabase, or in this process's memory when DATABASE_URL isn't set."""

import atexit
import os
import time
from functools import cache

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection, IntegrityError, ProgrammingError
from psycopg.errors import DeadlockDetected
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

SCHEMA = "undercover"
# Supabase allows 15 connections in all (docs/specs/data.md). An idle one is
# closed after this many seconds, before the pooler drops it.
MAX_CONNECTIONS = 2
IDLE_SECONDS = 240
CONNECT_SECONDS = 10
# Two processes that set up a new schema at once get in each other's way, so try
# this many times.
SETUP_TRIES = 5
SETUP_SECONDS = 1.0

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
    try:
        set_up(saver)
    except Exception:
        pool.close()
        raise
    return saver


def set_up(saver: PostgresSaver) -> None:
    """Create the tables that progress is saved in, unless they're there."""
    for tries_left in reversed(range(SETUP_TRIES)):
        try:
            return saver.setup()
        except (DeadlockDetected, IntegrityError, ProgrammingError):
            if not tries_left:
                raise
            time.sleep(SETUP_SECONDS)


def checkpointer() -> BaseCheckpointSaver:
    """Where to save progress, by the settings."""
    url = os.getenv("DATABASE_URL")
    return on_supabase(url) if url else memory
