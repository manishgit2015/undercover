"""Every test the product's documents name exists."""

import re
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"

# What a verification case may quote besides a test: a command or an API request.
NOT_A_TEST = (
    "uv ",
    "npm ",
    "npx ",
    "git ",
    "GET ",
    "POST ",
    "PUT ",
    "PATCH ",
    "DELETE ",
)


def read(paths: Iterable[Path]) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def documents() -> str:
    """The documents that describe the product today. The folders in docs/changes/
    are history, and may name tests that a later change replaced."""
    folders = (DOCS, DOCS / "specs", DOCS / "architecture")
    return read(path for folder in folders for path in folder.glob("*.md"))


def test_every_python_test_the_documents_name_exists():
    cited = set(re.findall(r"\b(test_\w+)\b(?!\.py)", documents()))
    packages = ("backend", "agent", "scoring")
    tests = read(p for name in packages for p in (ROOT / name).glob("tests/**/*.py"))
    assert cited
    assert {name for name in cited if f"def {name}(" not in tests} == set()


def test_every_dashboard_test_a_verification_case_names_exists():
    """The dashboard's and Playwright's tests are named by their sentences."""
    cases = re.findall(r"^\| VC-.*\| (.*) \|$", documents(), re.MULTILINE)
    quoted = {name for case in cases for name in re.findall(r"`([^`]*)`", case)}
    cited = {n for n in quoted if " " in n and not n.startswith(NOT_A_TEST)}
    tests = read([*ROOT.glob("dashboard/src/**/*.test.ts*"), *ROOT.glob("e2e/*.ts")])
    assert cited
    assert {name for name in cited if f'"{name}"' not in tests} == set()
