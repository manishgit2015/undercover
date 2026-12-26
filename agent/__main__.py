"""Work the queue with the UnderCover Agent:
uv run -m agent [CLM-1001 | --cap N]"""

import errno
import io
import os
import socket
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager

from dotenv import load_dotenv

from agent.main import work_claim, work_queue

USAGE = "Usage: uv run -m agent [CLM-1001 | --cap N]"
STOPPED = "Stopped. The next run carries on with the claim it was working."
RUNNING = "The agent is already running. Wait for it to end, or stop it with Ctrl+C."
# One agent command runs at a time (NFR-CONC-01). It holds this port on localhost,
# which the system frees however the command ends. Nothing listens on it.
LOCK_PORT = 8004


@contextmanager
def only_one() -> Iterator[None]:
    """Refuse to start while another agent command is running, because it would
    carry on with the claim that one is working."""
    with socket.socket() as lock:
        try:
            lock.bind(("127.0.0.1", LOCK_PORT))
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise
            print(RUNNING, file=sys.stderr)
            sys.exit(1)
        yield


def stoppable(work: Callable[[], object]) -> None:
    """Run work so that Ctrl+C ends the command at once, without waiting for a
    model call to return. Every step is saved, so nothing is lost."""
    with only_one():
        future = ThreadPoolExecutor(1).submit(work)
        try:
            while not wait([future], timeout=0.2).done:
                pass
        except KeyboardInterrupt:
            print(STOPPED, file=sys.stderr, flush=True)
            os._exit(130)
        future.result()


def main(args: list[str]) -> None:
    """Work the claim named on the command line, or run the queue, capped at
    N new claims when --cap N is given."""
    # Redirected output on Windows is in the ANSI code page by default, which
    # can't hold every character a claim or a model's summary may contain.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    match args:
        case []:
            stoppable(work_queue)
        case ["--cap", number] if number.isdecimal() and int(number) > 0:
            stoppable(lambda: work_queue(int(number)))
        case [claim_id] if not claim_id.startswith("-"):
            stoppable(lambda: print(work_claim(claim_id)))
        case _:
            print(USAGE, file=sys.stderr)
            sys.exit(2)


if __name__ == "__main__":
    load_dotenv(override=True)
    main(sys.argv[1:])
