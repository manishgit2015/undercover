"""The versions of the claim agent's configuration, and of the improver's recipe."""

import difflib
import os
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy import Connection, Table, select

from backend.common import Statement
from backend.database import ROOT, configurations, handlers, load, recipes
from backend.models import (
    LARGEST_ID,
    AllowedModel,
    Configuration,
    ConfigurationDiff,
    ConfigurationVersion,
    DiffLine,
    Recipe,
    RecipeDiff,
)

router = APIRouter(prefix="/api")
INSTRUCTIONS = ROOT / "backend" / "instructions"
Version = Annotated[int, Path(ge=1, le=LARGEST_ID)]

FIRST_MODEL = "openai/gpt-6-luna"
FIRST_EFFORT = "low"
# The effort of a model that isn't told how hard to think. Luna has a real "none".
UNTOLD = "default"
# A diff shows this many unchanged lines around each change.
CONTEXT = 3

configuration_view = select(
    configurations, handlers.c.name.label("approved_by")
).outerjoin(handlers, handlers.c.handler_id == configurations.c.approver_id)
recipe_view = select(recipes, handlers.c.name.label("approved_by")).outerjoin(
    handlers, handlers.c.handler_id == recipes.c.approver_id
)


def first_versions() -> dict[Table, list[dict[str, Any]]]:
    """Version 1 of the configuration and of the recipe, as rows for the seed."""
    return {
        configurations: [
            {
                "version": 1,
                "instructions": (INSTRUCTIONS / "claim.md").read_text("utf-8"),
                "model": FIRST_MODEL,
                "reasoning_effort": FIRST_EFFORT,
                "reason": "The claim agent as our team wrote it",
                "kept": True,
            }
        ],
        recipes: [
            {
                "version": 1,
                "recipe": (INSTRUCTIONS / "recipe.md").read_text("utf-8"),
                "reason": "The first recipe, from our team's lab",
            }
        ],
    }


def only_model() -> str | None:
    """The model that MODEL_NAME puts in place of every version's, for free use."""
    return os.getenv("MODEL_NAME") or None


def allowed_models() -> list[AllowedModel]:
    """The models the claim agent may use, with their efforts and prices."""
    if name := only_model():
        return [
            AllowedModel(
                model=name, reasoning_efforts=[UNTOLD], input_price=0, output_price=0
            )
        ]
    return [AllowedModel(**record) for record in load("models.json")]


def served(row: dict[str, Any]) -> dict[str, Any]:
    """A version as it's used, with MODEL_NAME's model when it's set."""
    if name := only_model():
        return row | {"model": name, "reasoning_effort": UNTOLD}
    return row


def current_version(db: Connection) -> int:
    """The version in use: the newest that was kept."""
    kept = select(configurations.c.version).where(configurations.c.kept)
    newest = kept.order_by(configurations.c.version.desc()).limit(1)
    return db.execute(newest).scalar_one()


def find_version(db: Connection, version: int) -> dict[str, Any]:
    """Return one version of the configuration, or raise a 404."""
    query = configuration_view.where(configurations.c.version == version)
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"Version {version} not found")
    return served(dict(row))


def find_recipe(db: Connection, version: int) -> dict[str, Any]:
    """Return one version of the recipe, or raise a 404."""
    query = recipe_view.where(recipes.c.version == version)
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"Recipe version {version} not found")
    return dict(row)


def newest_recipe(db: Connection) -> dict[str, Any]:
    """The recipe that the next round follows."""
    newest = recipe_view.order_by(recipes.c.version.desc()).limit(1)
    return dict(db.execute(newest).mappings().one())


def compare(old: str, new: str) -> list[DiffLine]:
    """The lines that differ between two texts, with a few unchanged ones around
    each change, and a gap where unchanged lines are left out."""
    before, after = old.splitlines(), new.splitlines()
    lines: list[DiffLine] = []
    gap = DiffLine(kind="gap", text="", old_line=None, new_line=None)
    end = 0  # of the old text shown so far
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for group in matcher.get_grouped_opcodes(CONTEXT):
        if group[0][1] > end:
            lines.append(gap)
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                lines += [
                    DiffLine(
                        kind="same", text=before[i], old_line=i + 1, new_line=j + 1
                    )
                    for i, j in zip(range(i1, i2), range(j1, j2), strict=True)
                ]
                continue
            lines += [
                DiffLine(kind="removed", text=before[i], old_line=i + 1, new_line=None)
                for i in range(i1, i2)
            ]
            lines += [
                DiffLine(kind="added", text=after[j], old_line=None, new_line=j + 1)
                for j in range(j1, j2)
            ]
        end = group[-1][2]
    if lines and end < len(before):
        lines.append(gap)
    return lines


def compare_versions(old: dict[str, Any], new: dict[str, Any]) -> ConfigurationDiff:
    """What a version, or a proposal for one, changes from another."""
    return ConfigurationDiff(
        based_on=old["version"],
        model_before=old["model"],
        model_after=new["model"],
        reasoning_effort_before=old["reasoning_effort"],
        reasoning_effort_after=new["reasoning_effort"],
        lines=compare(old["instructions"], new["instructions"]),
    )


@router.get("/configurations", operation_id="list_configurations")
def list_configurations(db: Statement) -> list[ConfigurationVersion]:
    """List every version of the claim agent's configuration, newest first."""
    current = current_version(db)
    rows = db.execute(configuration_view.order_by(configurations.c.version.desc()))
    return [
        ConfigurationVersion(**served(dict(row)), current=row["version"] == current)
        for row in rows.mappings()
    ]


@router.get("/configurations/current", operation_id="get_current_configuration")
def get_current_configuration(db: Statement) -> Configuration:
    """Get the configuration the claim agent works with now, with no scores."""
    return Configuration(**find_version(db, current_version(db)))


@router.get("/configurations/{version}", operation_id="get_configuration")
def get_configuration(version: Version, db: Statement) -> Configuration:
    """Get one version of the claim agent's configuration, with no scores."""
    return Configuration(**find_version(db, version))


@router.get("/configurations/{version}/diff", operation_id="get_configuration_diff")
def get_configuration_diff(version: Version, db: Statement) -> ConfigurationDiff:
    """Get what a version changed from the version it was made from."""
    new = find_version(db, version)
    if new["based_on"] is None:
        raise HTTPException(404, f"Version {version} wasn't made from another")
    return compare_versions(find_version(db, new["based_on"]), new)


@router.get("/recipes", operation_id="list_recipes")
def list_recipes(db: Statement) -> list[Recipe]:
    """List every version of the improver's recipe, newest first."""
    rows = db.execute(recipe_view.order_by(recipes.c.version.desc())).mappings()
    return [Recipe(**row) for row in rows]


@router.get("/recipes/{version}/diff", operation_id="get_recipe_diff")
def get_recipe_diff(version: Version, db: Statement) -> RecipeDiff:
    """Get what a version of the recipe changed from the version before it."""
    new = find_recipe(db, version)
    if version == 1:
        raise HTTPException(404, "Version 1 of the recipe wasn't made from another")
    old = find_recipe(db, version - 1)
    return RecipeDiff(
        based_on=old["version"], lines=compare(old["recipe"], new["recipe"])
    )
