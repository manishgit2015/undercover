"""Work one claim with the UnderCover Agent: uv run -m agent CLM-1001"""

import io
import os
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait

from dotenv import load_dotenv

from agent.lock import AlreadyRunningError, take
from agent.main import work_claim

USAGE = "Usage: uv run -m agent CLM-1001"
STOPPED = "Stopped. The next dispatch carries on with the claim."
RUNNING = "The agent is already running. Wait for it to end, or stop it with Ctrl+C."


def stoppable(work: Callable[[], object]) -> None:
    """Run work so that Ctrl+C ends the command at once, without waiting for a
    model call to return. Every step is saved, so nothing is lost."""
    try:
        lock = take()
    except AlreadyRunningError:
        print(RUNNING, file=sys.stderr)
        sys.exit(1)
    with lock:
        future = ThreadPoolExecutor(1).submit(work)
        try:
            while not wait([future], timeout=0.2).done:
                pass
        except KeyboardInterrupt:
            print(STOPPED, file=sys.stderr, flush=True)
            os._exit(130)
        future.result()


def main(args: list[str]) -> None:
    """Work the claim named on the command line."""
    # Redirected output on Windows is in the ANSI code page by default, which
    # can't hold every character a claim may contain.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    match args:
        case [claim_id] if not claim_id.startswith("-"):
            stoppable(lambda: print(work_claim(claim_id)))
        case _:
            print(USAGE, file=sys.stderr)
            sys.exit(2)


if __name__ == "__main__":
    load_dotenv(override=True)
    main(sys.argv[1:])
