"""Score the agent's decisions on the queue: uv run -m scoring"""

import sys

import httpx

from scoring.score import (
    BACKEND_URL,
    DATA,
    fetch_decisions,
    load_labels,
    meets_targets,
    report,
    score,
    wording_sections,
)


def main(args: list[str]) -> int:
    """Score the queue. Returns 1 when a target is missed."""
    if args:
        print("Usage: uv run -m scoring", file=sys.stderr)
        return 2
    labels = load_labels()
    sections = wording_sections(
        (DATA / "policy_wording.md").read_text(encoding="utf-8")
    )
    with httpx.Client(base_url=BACKEND_URL, timeout=30) as client:
        results = score(fetch_decisions(client, sorted(labels)), labels, sections)
    print("\n".join(report(results)))
    return 0 if meets_targets(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
