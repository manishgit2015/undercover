"""Every test the product's documents name exists."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
PACKAGES = ("backend", "agent", "scoring")


def documents() -> str:
    """The documents that describe the product today. The folders in docs/changes/
    are history, and may name tests that a later change replaced."""
    paths = [
        *DOCS.glob("*.md"),
        *DOCS.glob("specs/*.md"),
        *DOCS.glob("architecture/*.md"),
    ]
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def names(pattern: str, *globs: str) -> set[str]:
    """What the pattern finds in the test files."""
    paths = [path for glob in globs for path in ROOT.glob(glob)]
    return {
        name for path in paths for name in re.findall(pattern, path.read_text("utf-8"))
    }


def test_every_python_test_the_documents_name_exists():
    cited = set(re.findall(r"`(test_\w+)`", documents()))
    tests = names(r"def (test_\w+)\(", *(f"{p}/tests/*.py" for p in PACKAGES))
    assert cited
    assert cited - tests == set()


def test_every_dashboard_test_a_verification_case_names_exists():
    """The dashboard's and Playwright's tests are named by their sentences."""
    cases = re.findall(r"^\| VC-.*\| (.*) \|$", documents(), re.MULTILINE)
    quoted = {name for case in cases for name in re.findall(r"`([^`]*)`", case)}
    cited = {name for name in quoted if " " in name}
    commands = {name for name in cited if name.startswith(("uv run ", "npm run "))}
    tests = names(
        r'\b(?:it|test)\("([^"]+)"', "dashboard/src/**/*.test.ts*", "e2e/*.ts"
    )
    assert cited - commands
    assert cited - commands - tests == set()
