"""The improver's rounds: what's kept of each, what it has cost, and what a handler can
do with one. The operations it works through are in improving.py."""

from collections import defaultdict
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy import (
    ColumnElement,
    Connection,
    RowMapping,
    ScalarSelect,
    exists,
    func,
    select,
    update,
)

from backend import agent_service
from backend.auth import SeniorHandler
from backend.common import Database, Statement, now
from backend.configurations import compare, compare_versions, find_recipe, find_version
from backend.database import (
    claims,
    configurations,
    handlers,
    improver_calls,
    model_calls,
    platform_settings,
    proposals,
    recipes,
    rounds,
    runs,
    work,
)
from backend.evaluations import average_scores, counted_evaluations, grades
from backend.models import (
    LARGEST_ID,
    DecideProposalRequest,
    Handler,
    Proposal,
    ProposalSummary,
    RecipeDiff,
    Round,
    RoundCost,
    RoundEvaluation,
    SettingsRecord,
    VersionScores,
)
from backend.platform_settings import settings_view

router = APIRouter(prefix="/api")
RoundId = Annotated[int, Path(ge=1, le=LARGEST_ID)]
ProposalId = Annotated[int, Path(ge=1, le=LARGEST_ID)]

# The stages in which the agent's service is at work, and those that wait for a handler.
WORKING = ("first_evaluations", "improving", "evaluating")
WAITING = ("change_waiting", "recipe_waiting")
OPEN = (*WORKING, *WAITING)


def costs_of(round_id: ColumnElement[int]) -> dict[str, ScalarSelect[float]]:
    """What a round has cost: the improver's model calls, its evaluations' and the
    judge's."""

    def total(cost: ColumnElement[float]) -> Any:
        return select(func.coalesce(func.sum(cost), 0.0))

    improver = total(improver_calls.c.cost).where(improver_calls.c.round_id == round_id)
    evaluations = (
        total(model_calls.c.cost)
        .select_from(model_calls.join(work).join(runs, runs.c.run_id == work.c.run_id))
        .where(runs.c.round_id == round_id)
    )
    copies = claims.alias()
    judge = (
        total(grades.c.cost)
        .select_from(
            grades.join(copies, copies.c.claim_id == grades.c.claim_id).join(
                runs, runs.c.run_id == copies.c.run_id
            )
        )
        .where(runs.c.round_id == round_id)
    )
    return {
        "improver": improver.scalar_subquery(),
        "evaluations": evaluations.scalar_subquery(),
        "judge": judge.scalar_subquery(),
    }


COSTS = costs_of(rounds.c.round_id)
SPENT = COSTS["improver"] + COSTS["evaluations"] + COSTS["judge"]
LIMIT = (
    select(platform_settings.c.spending_limit)
    .where(platform_settings.c.settings_id == rounds.c.settings_id)
    .scalar_subquery()
)
# Whether a claim may start: a round's copy may until the round has spent its limit.
OVER_LIMIT = exists().where(
    rounds.c.round_id == runs.c.round_id,
    runs.c.run_id == claims.c.run_id,
    SPENT >= LIMIT,
)
WITHIN_LIMIT = ~OVER_LIMIT

starters, stoppers = handlers.alias(), handlers.alias()
round_view = (
    select(
        rounds,
        starters.c.name.label("started_by"),
        stoppers.c.name.label("stopped_by"),
        *(cost.label(f"{name}_cost") for name, cost in COSTS.items()),
    )
    .join(starters, starters.c.handler_id == rounds.c.starter_id)
    .outerjoin(stoppers, stoppers.c.handler_id == rounds.c.stopper_id)
    .order_by(rounds.c.round_id.desc())
)
proposal_view = (
    select(proposals, handlers.c.name.label("decided_by"))
    .outerjoin(handlers, handlers.c.handler_id == proposals.c.handler_id)
    .order_by(proposals.c.proposal_id)
)


def over_limit(db: Connection, claim_id: str) -> str | None:
    """Why a round's copy can't start, if it's that the round has spent its limit."""
    spent = select(claims.c.claim_id).where(claims.c.claim_id == claim_id, OVER_LIMIT)
    if db.execute(spent).first() is None:
        return None
    return "can't start, because its round has spent its limit"


def to_round(
    row: RowMapping, settings: SettingsRecord, found: dict[str, list[RowMapping]]
) -> Round:
    """Build a round from its row and what belongs to it."""
    tried = found["versions"][0]["version"] if found["versions"] else None
    recipe = found["recipes"][0]["version"] if found["recipes"] else None
    costs = {name: row[f"{name}_cost"] for name in COSTS}
    return Round(
        **row,
        settings=settings,
        evaluations=[RoundEvaluation(**run) for run in found["runs"]],
        proposals=[ProposalSummary(**proposal) for proposal in found["proposals"]],
        version=tried,
        new_recipe=recipe,
        cost=RoundCost(**costs, total=sum(costs.values())),
    )


def read_rounds(db: Connection) -> list[Round]:
    """Every round, newest first."""
    parts = {
        "runs": select(runs).order_by(runs.c.run_id),
        "proposals": proposal_view,
        "versions": select(configurations.c.version, configurations.c.round_id),
        "recipes": select(recipes.c.version, recipes.c.round_id),
    }
    found: dict[int, dict[str, list[RowMapping]]] = defaultdict(
        lambda: {name: [] for name in parts}
    )
    for name, query in parts.items():
        belongs = query.selected_columns["round_id"].is_not(None)
        for row in db.execute(query.where(belongs)).mappings():
            found[row["round_id"]][name].append(row)
    settings = {
        row["settings_id"]: SettingsRecord(**row)
        for row in db.execute(settings_view).mappings()
    }
    rows = db.execute(round_view).mappings().all()
    return [to_round(r, settings[r["settings_id"]], found[r["round_id"]]) for r in rows]


def read_round(db: Connection, round_id: int) -> Round:
    """One round, or a 404."""
    for found in read_rounds(db):
        if found.round_id == round_id:
            return found
    raise HTTPException(404, f"Round {round_id} not found")


def refusal(stage: str, round_id: int) -> str:
    """Why a round in this stage won't take what was sent."""
    if stage == "stopped":
        return f"Round {round_id} was stopped"
    if stage == "finished":
        return f"Round {round_id} has finished"
    if stage in WAITING:
        return f"Round {round_id} is waiting for a handler"
    return f"Round {round_id} isn't ready for that"


def advance(
    db: Connection, round_id: int, stages: tuple[str, ...], **new: Any
) -> RowMapping:
    """Change a round that's in one of these stages, or raise a 404 or a 409. It's one
    conditional update, so a stop at the same moment is never undone."""
    changed = db.execute(
        update(rounds)
        .where(rounds.c.round_id == round_id, rounds.c.stage.in_(stages))
        .values(**new)
        .returning(rounds)
    )
    row = changed.mappings().one_or_none()
    if row is None:
        query = select(rounds.c.stage).where(rounds.c.round_id == round_id)
        stage = db.execute(query).scalar_one_or_none()
        if stage is None:
            raise HTTPException(404, f"Round {round_id} not found")
        raise HTTPException(409, refusal(stage, round_id))
    return row


def cut(
    db: Connection,
    round_id: int,
    why: str,
    stopper_id: str | None = None,
    stages: tuple[str, ...] = OPEN,
) -> None:
    """Stop an open round and its evaluation. A version it was still trying is rolled
    back, and one it has already kept stays."""
    stopped = {"stage": "stopped", "open": None, "ended_at": now(), "ended_why": why}
    advance(db, round_id, stages, stopper_id=stopper_id, **stopped)
    going = (runs.c.round_id == round_id) & (runs.c.status == "running")
    db.execute(update(runs).where(going).values(status="stopped"))
    trying = (configurations.c.round_id == round_id) & configurations.c.kept.is_(None)
    db.execute(update(configurations).where(trying).values(kept=False))


def find_proposal(db: Connection, proposal_id: int) -> RowMapping:
    """One proposal's row, or a 404."""
    query = proposal_view.where(proposals.c.proposal_id == proposal_id)
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"Proposal {proposal_id} not found")
    return row


def show_proposal(db: Connection, proposal_id: int) -> Proposal:
    """A proposal, with what it changes from what its round started with."""
    row = find_proposal(db, proposal_id)
    query = select(rounds.c.started_from, rounds.c.recipe_version)
    [started] = db.execute(query.where(rounds.c.round_id == row["round_id"]))
    change = recipe = None
    if row["kind"] == "change":
        old = find_version(db, started.started_from)
        change = compare_versions(old, row["content"])
    else:
        old = find_recipe(db, started.recipe_version)
        lines = compare(old["recipe"], row["content"]["recipe"])
        recipe = RecipeDiff(based_on=old["version"], lines=lines)
    return Proposal(**row, change=change, recipe=recipe)


@router.get("/rounds", operation_id="list_rounds")
def list_rounds(db: Statement) -> list[Round]:
    """List the improver's rounds, newest first, with where the open one has got to."""
    return read_rounds(db)


@router.get("/rounds/{round_id}", operation_id="get_round")
def get_round(round_id: RoundId, db: Statement) -> Round:
    """Get one of the improver's rounds."""
    return read_round(db, round_id)


@router.get("/proposals/{proposal_id}", operation_id="get_proposal")
def get_proposal(proposal_id: ProposalId, db: Statement) -> Proposal:
    """Get one of the improver's proposals, with what it changes."""
    return show_proposal(db, proposal_id)


@router.get("/version-scores", operation_id="list_version_scores")
def list_version_scores(db: Statement) -> list[VersionScores]:
    """List every version's average scores on each set, from the rounds' evaluations."""
    counted = counted_evaluations(db)
    query = select(configurations.c.version).order_by(configurations.c.version)
    return [
        VersionScores(
            version=version,
            evaluation=average_scores(counted, version, "evaluation"),
            held_out=average_scores(counted, version, "held_out"),
        )
        for version in db.execute(query).scalars()
    ]


@router.post("/rounds/start", status_code=202, operation_id="start_round")
def start_round(handler: SeniorHandler) -> Handler:
    """Ask the improver for a round, started by the signed-in handler."""
    agent_service.start("/rounds", {"handler_id": handler.handler_id})
    return handler


@router.post("/rounds/{round_id}/stop", operation_id="stop_round")
def stop_round(handler: SeniorHandler, round_id: RoundId, db: Database) -> Round:
    """Stop an open round, after which nothing more is recorded but what it cost."""
    cut(db, round_id, f"{handler.name} stopped it.", handler.handler_id)
    return read_round(db, round_id)


@router.post(
    "/proposals/{proposal_id}/decide", status_code=202, operation_id="decide_proposal"
)
def decide_proposal(
    handler: SeniorHandler, proposal_id: ProposalId, request: DecideProposalRequest
) -> DecideProposalRequest:
    """Pass a handler's approval or rejection to the improver, which records it."""
    body = {"handler_id": handler.handler_id, **request.model_dump()}
    agent_service.start(f"/proposals/{proposal_id}/decision", body)
    return request
