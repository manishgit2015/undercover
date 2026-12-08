"""Score the agent: uv run -m scoring [--held-out | build-held-out]"""

import sys
from pathlib import Path

import httpx

from scoring.score import (
    BACKEND_URL,
    DATA,
    EVALS,
    build_held_out,
    fetch_decisions,
    load_labels,
    meets_targets,
    report,
    score,
    wording_sections,
)

HELD_OUT_DB = Path(__file__).parent / "held_out.db"


def main(args: list[str]) -> int:
    """Score the queue or the held-out claims, or build the held-out store.
    Returns 1 when a target is missed."""
    if args == ["build-held-out"]:
        count = build_held_out(HELD_OUT_DB, EVALS / "held_out_claims.json")
        print(f"Built {HELD_OUT_DB.name} with {count} held-out claims waiting")
        return 0
    labels = load_labels(held_out=args == ["--held-out"])
    sections = wording_sections(
        (DATA / "policy_wording.md").read_text(encoding="utf-8")
    )
    with httpx.Client(base_url=BACKEND_URL, timeout=30) as client:
        results = score(fetch_decisions(client, sorted(labels)), labels, sections)
    print("\n".join(report(results)))
    return 0 if meets_targets(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
