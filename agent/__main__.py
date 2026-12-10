"""Work the queue with the UnderCover Agent:
uv run -m agent [CLM-1001 | --cap N]"""

import sys

from agent.main import work_claim, work_queue

USAGE = "Usage: uv run -m agent [CLM-1001 | --cap N]"


def main(args: list[str]) -> None:
    """Work the claim named on the command line, or run the queue, capped at
    N new claims when --cap N is given."""
    match args:
        case []:
            work_queue()
        case ["--cap", number] if number.isdecimal() and int(number) > 0:
            work_queue(int(number))
        case [claim_id] if not claim_id.startswith("-"):
            print(work_claim(claim_id))
        case _:
            print(USAGE, file=sys.stderr)
            sys.exit(2)


if __name__ == "__main__":
    main(sys.argv[1:])
