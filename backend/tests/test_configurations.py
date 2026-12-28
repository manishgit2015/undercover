"""The versions of the claim agent's configuration, and of the improver's recipe."""

import pytest
from sqlalchemy import func, insert, select

from backend.configurations import INSTRUCTIONS, compare
from backend.database import configurations, engine, recipes


def current(client):
    return client.get("/api/configurations/current").json()


def add_version(kept: bool | None = True, based_on=1, **changes) -> int:
    """Add a version made from another, as a round does."""
    with engine().begin() as db:
        source = db.execute(
            select(configurations).where(configurations.c.version == based_on)
        )
        version = db.execute(select(func.max(configurations.c.version))).scalar_one()
        values = dict(source.mappings().one()) | {
            "version": version + 1,
            "based_on": based_on,
            "reason": "A rule for hotels",
            "kept": kept,
            "approver_id": "HND-01",
            "approved_at": "2026-12-28T10:00:00+00:00",
        }
        db.execute(insert(configurations).values(values | changes))
    return version + 1


def add_recipe(text: str) -> None:
    with engine().begin() as db:
        db.execute(insert(recipes).values(recipe=text, reason="Fewer rules"))


def show(lines) -> list[str]:
    """A diff as text, such as "- 2 The old line"."""
    signs = {"same": " ", "added": "+", "removed": "-", "gap": "…"}
    return [
        f"{signs[line['kind']]} {line['old_line'] or line['new_line'] or ''} "
        f"{line['text']}".strip()
        for line in lines
    ]


def test_the_first_version_is_the_claim_agent_as_it_was(client):
    [first] = client.get("/api/configurations").json()
    assert first == {
        "version": 1,
        "instructions": (INSTRUCTIONS / "claim.md").read_text("utf-8"),
        "model": "openai/gpt-6-luna",
        "reasoning_effort": "low",
        "reason": "The claim agent as our team wrote it",
        "based_on": None,
        "round_id": None,
        "approved_by": None,
        "approved_at": None,
        "kept": True,
        "current": True,
    }
    [recipe] = client.get("/api/recipes").json()
    assert recipe["version"] == 1
    assert recipe["recipe"] == (INSTRUCTIONS / "recipe.md").read_text("utf-8")
    assert recipe["recipe"].startswith("1. Call read_results")


def test_the_current_version_is_the_newest_one_kept(client):
    second = add_version(model="google/gemini-3.5-flash-lite")
    third = add_version(kept=False, instructions="Rolled back")
    fourth = add_version(kept=None, instructions="Not decided yet")
    listed = client.get("/api/configurations").json()
    assert [v["version"] for v in listed] == [fourth, third, second, 1]
    assert [v["current"] for v in listed] == [False, False, True, False]
    assert (listed[0]["approved_by"], listed[0]["kept"]) == ("Dana Whitfield", None)
    assert current(client)["version"] == second
    assert client.get(f"/api/configurations/{third}").json()["instructions"] == (
        "Rolled back"
    )


def test_a_run_records_the_version_in_use(client):
    agents = {"agents": 3}
    first = client.post("/api/dispatches", json=agents).json()
    assert (first["version"], first["model"]) == (1, "openai/gpt-6-luna")
    add_version(model="google/gemini-3.5-flash-lite", reasoning_effort="minimal")
    second = client.post("/api/dispatches", json=agents).json()
    evaluation = agents | {"claim_set": "held_out", "tiny": True}
    third = client.post("/api/evaluations", json=evaluation).json()
    for run in (second, third):
        assert (run["version"], run["model"], run["reasoning_effort"]) == (
            2,
            "google/gemini-3.5-flash-lite",
            "minimal",
        )


def test_model_name_replaces_every_versions_model(client, monkeypatch):
    add_version(model="google/gemini-3.5-flash-lite", reasoning_effort="minimal")
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    versions = client.get("/api/configurations").json()
    versions += [current(client), client.get("/api/configurations/1").json()]
    assert {(v["model"], v["reasoning_effort"]) for v in versions} == {
        ("openrouter/free", "default")
    }
    assert client.get("/api/settings").json()["models"] == [
        {
            "model": "openrouter/free",
            "reasoning_efforts": ["default"],
            "input_price": 0,
            "output_price": 0,
        }
    ]


def test_a_diff_is_against_the_version_it_was_made_from(client):
    add_version(kept=False, instructions="Rolled back")
    text = (INSTRUCTIONS / "claim.md").read_text("utf-8")
    third = add_version(instructions=f"{text}A new rule.\n", reasoning_effort="medium")
    diff = client.get(f"/api/configurations/{third}/diff").json()
    assert diff["based_on"] == 1
    assert (diff["reasoning_effort_before"], diff["reasoning_effort_after"]) == (
        "low",
        "medium",
    )
    assert diff["model_before"] == diff["model_after"] == "openai/gpt-6-luna"
    changed = [line for line in diff["lines"] if line["kind"] in ("added", "removed")]
    assert [line["text"] for line in changed] == ["A new rule."]


def test_a_recipes_diff_is_against_the_one_before(client):
    add_recipe("1. Read.\n2. Think.")
    add_recipe("1. Read.\n2. Think twice.")
    diff = client.get("/api/recipes/3/diff").json()
    assert diff["based_on"] == 2
    assert show(diff["lines"]) == ["1 1. Read.", "- 2 2. Think.", "+ 2 2. Think twice."]


@pytest.mark.parametrize(
    "path",
    [
        "/configurations/9",
        "/configurations/9/diff",
        "/configurations/1/diff",
        "/recipes/9/diff",
        "/recipes/1/diff",
    ],
)
def test_a_version_or_a_diff_that_isnt_there(client, path):
    assert client.get(f"/api{path}").status_code == 404


def test_a_diff_shows_each_change_with_a_few_lines_around_it():
    old = [f"Line {n}" for n in range(1, 21)]
    new = [*old[:9], "A new line", *old[10:]]
    lines = [line.model_dump() for line in compare("\n".join(old), "\n".join(new))]
    assert show(lines) == [
        "…",
        "7 Line 7",
        "8 Line 8",
        "9 Line 9",
        "- 10 Line 10",
        "+ 10 A new line",
        "11 Line 11",
        "12 Line 12",
        "13 Line 13",
        "…",
    ]
    assert lines[6]["new_line"] == 11


def test_the_same_text_has_no_diff():
    assert compare("Same\ntext", "Same\ntext") == []
    assert [line.kind for line in compare("", "First")] == ["added"]
