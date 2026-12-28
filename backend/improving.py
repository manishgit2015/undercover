"""What the improver and its service record of a round, and the rules it works by. The
improver only asks: the estimate, the spending limit, what may be proposed and the
verdict are all decided here."""

import re
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, RowMapping, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from backend.common import Database, Statement, add, dollars, now
from backend.configurations import (
    allowed_models,
    current_version,
    find_version,
    newest_recipe,
)
from backend.database import (
    claims,
    configurations,
    handlers,
    improver_calls,
    proposals,
    recipes,
    rounds,
    runs,
)
from backend.evaluations import (
    average_scores,
    counted_evaluations,
    find_mistakes,
    make_copies,
    set_size,
)
from backend.models import (
    ChangeRequest,
    ClaimSet,
    CreatedEvaluation,
    CreateRoundRequest,
    EarlierRound,
    ImproverCall,
    ImproverCallRequest,
    PlannedEvaluations,
    Proposal,
    ReasonRequest,
    RecipeRequest,
    RecordDecisionRequest,
    Results,
    Round,
    RoundEvaluationRequest,
    RoundScores,
    Run,
    Scores,
    SetScores,
    StartEvaluationRequest,
)
from backend.platform_settings import current_settings
from backend.rounds import (
    OPEN,
    WORKING,
    ProposalId,
    RoundId,
    advance,
    cut,
    find_proposal,
    read_round,
    read_rounds,
    refusal,
    show_proposal,
)
from backend.rule import RULE, keep_or_roll_back, missing_from, named
from backend.runs import create_run, stop_running, usage

router = APIRouter(prefix="/api")

# The evaluations that a version's scores need.
NEEDED: list[ClaimSet] = ["evaluation", "held_out", "held_out"]
# A claim's id, such as "CLM-1001" or "clm #1001".
CLAIM_ID = re.compile(r"\bCLM[\W_]*\d+", re.IGNORECASE)
# A number as it's written: "$1001", "1,001.50" and "1001.50" are each one amount, and
# "1001,1002" is two numbers.
NUMBER = re.compile(r"(?:\$\s?)?(?:\d{1,3}(?:,\d{3}(?!\d))+|\d+)(?:\.\d{1,2}(?!\d))?")
CUT_SHORT = "Its evaluations stopped partway, because the round had spent its limit."
UNGRADED = (
    "The judge graded nothing in one of its two held-out evaluations, so there's not "
    "enough to compare."
)
CUT_OFF = "The agent's service stopped while the round was being worked."


def names_a_claim(db: Connection, text: str) -> str | None:
    """Why a proposal can't be made, if it has a claim's id in it, or the number of a
    claim in the queue. The improver isn't sent a held-out claim's number."""
    queue = db.scalars(select(claims.c.claim_id).where(claims.c.run_id.is_(None)))
    numbers = {claim_id.split("-")[1] for claim_id in queue}
    written = [found[0] for found in CLAIM_ID.finditer(text)]
    written += [number for number in NUMBER.findall(text) if number in numbers]
    if not written:
        return None
    return (
        "A proposal can't name a claim, because the claim agent would be given its "
        f'answer. Take out "{" ".join(written[0].split())}".'
    )


def tried_version(db: Connection, round_id: int) -> RowMapping | None:
    """The version a round is trying or has tried, if it has got that far."""
    query = select(configurations).where(configurations.c.round_id == round_id)
    return db.execute(query).mappings().one_or_none()


def on_trial(db: Connection, round_id: int) -> int | None:
    """The version a round has yet to give a verdict on."""
    tried = tried_version(db, round_id)
    return tried["version"] if tried and tried["kept"] is None else None


def budget_left(found: Round) -> float:
    """What's left of a round's spending limit."""
    return max(0.0, found.settings.spending_limit - found.cost.total)


def highest_cost(db: Connection, model: str) -> float | None:
    """The highest average cost of a claim in any run so far on a model."""
    averages = (
        select(func.avg(usage.c.cost).label("cost"))
        .join(runs, runs.c.run_id == usage.c.run_id)
        .where(runs.c.model == model)
        .group_by(usage.c.run_id)
        .subquery()
    )
    return db.execute(select(func.max(averages.c.cost))).scalar_one()


def cost_of_a_claim(db: Connection, version: int) -> float:
    """What a claim is likely to cost on a version. A model with no runs yet costs the
    current one's, scaled by the larger of the ratios of their prices."""
    model = find_version(db, version)["model"]
    seen = highest_cost(db, model)
    if seen is not None:
        return seen
    current = find_version(db, current_version(db))["model"]
    prices = {allowed.model: allowed for allowed in allowed_models()}
    old, new = prices.get(current), prices.get(model)
    seen = highest_cost(db, current)
    if seen is None or not old or not new:
        return 0.0  # with nothing to go on, the limit still stops new claims
    return seen * max(
        new.input_price / old.input_price, new.output_price / old.output_price
    )


def cant_afford(
    db: Connection, found: Round, version: int, claim_sets: list[ClaimSet]
) -> str | None:
    """Why a round can't pay for these evaluations, or nothing when it can."""
    count = sum(set_size(db, claim_set) for claim_set in claim_sets)
    estimate = count * cost_of_a_claim(db, version)
    left = budget_left(found)
    if estimate <= left:
        return None
    return (
        f"Its evaluations could cost about {dollars(estimate)}, and {dollars(left)} of "
        "the round's spending limit is left."
    )


def settle(
    db: Connection, round_id: int, version: int, kept: bool, why: str, **new: Any
) -> None:
    """Record the verdict on the version a round tried. A kept one is now current."""
    stages = ("improving", "evaluating")
    advance(db, round_id, stages, stage="improving", kept=kept, why=why, **new)
    tried = update(configurations).where(configurations.c.version == version)
    db.execute(tried.values(kept=kept))


def find_senior(db: Connection, handler_id: str) -> None:
    """Check that a handler may change the agent, or raise a 403."""
    allowed = select(handlers.c.can_approve_over_limit)
    query = allowed.where(handlers.c.handler_id == handler_id)
    if not db.execute(query).scalar_one_or_none():
        raise HTTPException(403, f"{handler_id} can't change the agent")


def open_round(db: Connection) -> int | None:
    """The round that hasn't ended yet, if there is one."""
    query = select(rounds.c.round_id).where(rounds.c.open)
    return db.execute(query).scalar_one_or_none()


@router.post("/rounds", operation_id="create_round")
def create_round(request: CreateRoundRequest, db: Database) -> Round:
    """Create a round, with the settings and the recipe as they are now."""
    find_senior(db, request.handler_id)
    if going := open_round(db):
        raise HTTPException(409, f"Round {going} is still open")
    values = {
        "stage": "first_evaluations",
        "open": True,
        "thread_id": request.thread_id,
        "settings_id": current_settings(db).settings_id,
        "recipe_version": newest_recipe(db)["version"],
        "started_from": current_version(db),
        "starter_id": request.handler_id,
        "started_at": now(),
    }
    new = insert(rounds).values(**values).returning(rounds.c.round_id)
    try:
        round_id = db.execute(new).scalar_one()
    except IntegrityError as error:  # another start got there first
        raise HTTPException(409, "Another round has just started") from error
    return read_round(db, round_id)


@router.post("/runs/stop", operation_id="stop_runs")
def stop_runs(db: Database) -> list[Run]:
    """Mark a run or a round's work that ended with the agent's service as stopped."""
    stopped = stop_running(db)
    working = select(rounds.c.round_id).where(rounds.c.stage.in_(WORKING))
    for round_id in db.execute(working).scalars().all():
        cut(db, round_id, CUT_OFF, stages=WORKING)
    return stopped


@router.get("/rounds/{round_id}/results", operation_id="read_results")
def read_results(round_id: RoundId, db: Statement) -> Results:
    """Read what the improver works from, with only scores from the held-out set."""
    everything = {found.round_id: found for found in read_rounds(db)}
    found = everything.pop(round_id, None)
    if found is None:
        raise HTTPException(404, f"Round {round_id} not found")
    version = current_version(db)
    counted = counted_evaluations(db)
    if (version, "evaluation") not in counted:
        raise HTTPException(409, f"Version {version} hasn't been evaluated yet")
    current = find_version(db, version)
    settings = found.settings
    return Results(
        current_version=version,
        instructions=current["instructions"],
        model=current["model"],
        reasoning_effort=current["reasoning_effort"],
        scores=SetScores(
            evaluation=average_scores(counted, version, "evaluation"),
            held_out=average_scores(counted, version, "held_out"),
        ),
        evaluation_set=find_mistakes(db, counted, version),
        earlier_rounds=[earlier_round(db, past) for past in everything.values()],
        objectives_on_the_held_out_set=settings.objectives,
        noise=settings.noise,
        tolerance=settings.tolerance,
        rule=RULE,
        budget_left=round(budget_left(found), 4),
        models_allowed=allowed_models(),
    )


def earlier_round(db: Connection, past: Round) -> EarlierRound:
    """What the improver is told of an earlier round."""
    tried = find_version(db, past.version) if past.version else {}
    return EarlierRound(
        round_id=past.round_id,
        recipe_version=past.recipe_version,
        version=past.version,
        model=tried.get("model"),
        reasoning_effort=tried.get("reasoning_effort"),
        reason=tried.get("reason"),
        kept=past.kept,
        why=past.why or past.ended_why,
        held_out_before=past.before,
        held_out_after=past.after,
        rejections=[p.rejection for p in past.proposals if p.rejection],
    )


def refuse_change(db: Connection, round_id: int, request: ChangeRequest) -> str | None:
    """What's wrong with a proposed change, before any handler sees it."""
    if named_claim := names_a_claim(db, f"{request.instructions}\n{request.reason}"):
        return named_claim
    allowed = {model.model: model.reasoning_efforts for model in allowed_models()}
    if request.reasoning_effort not in allowed.get(request.model, []):
        return (
            f"{request.model} at {request.reasoning_effort} isn't allowed. Choose from "
            "the models allowed."
        )
    if tried := tried_version(db, round_id):
        return (
            f"This round has already tried version {tried['version']}, and a round "
            "tries one."
        )
    current = find_version(db, current_version(db))
    fields = ("instructions", "model", "reasoning_effort")
    if all(getattr(request, name) == current[name] for name in fields):
        return "That changes nothing in the current version."
    return None


def refuse_recipe(db: Connection, round_id: int, request: RecipeRequest) -> str | None:
    """What's wrong with a proposed recipe, before any handler sees it."""
    if named_claim := names_a_claim(db, f"{request.recipe}\n{request.reason}"):
        return named_claim
    if version := on_trial(db, round_id):
        return f"Evaluate version {version} first."
    newest = newest_recipe(db)
    if newest["round_id"] == round_id:
        return "This round has already changed the recipe, and a round changes it once."
    if request.recipe == newest["recipe"]:
        return "That changes nothing in the recipe."
    return None


def propose(
    db: Connection, round_id: int, kind: str, request: ReasonRequest
) -> Proposal:
    """Record a proposal, which its round then waits for a handler to decide."""
    content = request.model_dump()
    reason = content.pop("reason")
    advance(db, round_id, ("improving",), stage=f"{kind}_waiting")
    new = insert(proposals).values(
        round_id=round_id, kind=kind, content=content, reason=reason, proposed_at=now()
    )
    proposal_id = db.execute(new.returning(proposals.c.proposal_id)).scalar_one()
    return show_proposal(db, proposal_id)


@router.post("/rounds/{round_id}/change-proposals", operation_id="propose_change")
def propose_change(round_id: RoundId, request: ChangeRequest, db: Database) -> Proposal:
    """Propose a new version of the claim agent's configuration, for a handler."""
    if problem := refuse_change(db, round_id, request):
        raise HTTPException(422, problem)
    return propose(db, round_id, "change", request)


@router.post("/rounds/{round_id}/recipe-proposals", operation_id="propose_recipe")
def propose_recipe(round_id: RoundId, request: RecipeRequest, db: Database) -> Proposal:
    """Propose a new version of the improver's recipe, for a handler to decide."""
    if problem := refuse_recipe(db, round_id, request):
        raise HTTPException(422, problem)
    return propose(db, round_id, "recipe", request)


@router.post(
    "/proposals/{proposal_id}/decision", operation_id="record_proposal_decision"
)
def record_proposal_decision(
    proposal_id: ProposalId, request: RecordDecisionRequest, db: Database
) -> Proposal:
    """Record a handler's decision on a proposal; an approval saves the new version."""
    find_senior(db, request.handler_id)
    proposal = find_proposal(db, proposal_id)
    round_id = proposal["round_id"]
    decided = db.execute(
        update(proposals)
        .where(proposals.c.proposal_id == proposal_id, proposals.c.approved.is_(None))
        .values(
            approved=request.approved,
            handler_id=request.handler_id,
            decided_at=now(),
            rejection=request.reason,
        )
    )
    if not decided.rowcount:
        raise HTTPException(409, f"Proposal {proposal_id} has already been decided")
    stage = f"{proposal['kind']}_waiting"
    started = advance(db, round_id, (stage,), stage="improving")
    if request.approved:
        target = configurations if proposal["kind"] == "change" else recipes
        values = proposal["content"] | {
            "version": select(func.max(target.c.version) + 1).scalar_subquery(),
            "reason": proposal["reason"],
            "round_id": round_id,
            "approver_id": request.handler_id,
            "approved_at": now(),
        }
        if target is configurations:
            values["based_on"] = started["started_from"]
        db.execute(insert(target).values(**values))
    return show_proposal(db, proposal_id)


@router.post("/rounds/{round_id}/begin-evaluations", operation_id="begin_evaluations")
def begin_evaluations(round_id: RoundId, db: Database) -> PlannedEvaluations:
    """Say which evaluations a round runs next, or why it can't pay for them."""
    found = read_round(db, round_id)
    first = found.stage == "first_evaluations"
    version = found.started_from if first else on_trial(db, round_id)
    if version is None:
        raise HTTPException(
            409, "There's no new version to evaluate. Propose a change first."
        )
    claim_sets = still_needed(db, version) if first else NEEDED
    refused = cant_afford(db, found, version, claim_sets)
    if refused and first:
        cut(db, round_id, f"Version {version} needs its first scores. {refused}")
    elif refused:
        settle(db, round_id, version, kept=False, why=refused)
    else:
        stage = "first_evaluations" if first else "evaluating"
        from_stage = stage if first else "improving"
        advance(db, round_id, (from_stage,), stage=stage, planned=len(claim_sets))
    return PlannedEvaluations(claim_sets=[] if refused else claim_sets, refused=refused)


def still_needed(db: Connection, version: int) -> list[ClaimSet]:
    """The evaluations that a version's scores still lack."""
    counted = counted_evaluations(db)
    have = {key: len(found) for key, found in counted.items() if key[0] == version}
    needed: list[ClaimSet] = []
    for claim_set in NEEDED:
        if have.get((version, claim_set)):
            have[version, claim_set] -= 1
        else:
            needed.append(claim_set)
    return needed


@router.post("/rounds/{round_id}/evaluations", operation_id="create_round_evaluation")
def create_round_evaluation(
    round_id: RoundId, request: RoundEvaluationRequest, db: Database
) -> CreatedEvaluation:
    """Create one of a round's evaluations, of the whole set, on its version."""
    evaluating = ("first_evaluations", "evaluating")
    # It changes nothing, but a stop at the same moment waits for it and finds the run.
    started = advance(db, round_id, evaluating, open=True)
    trying = started["stage"] == "evaluating"
    version = on_trial(db, round_id) if trying else started["started_from"]
    agents = read_round(db, round_id).settings.agents
    evaluation = StartEvaluationRequest(
        agents=agents, claim_set=request.claim_set, tiny=False
    )
    run = create_run(
        db, version, kind="evaluation", round_id=round_id, **evaluation.model_dump()
    )
    return make_copies(db, evaluation, run)


@router.post("/rounds/{round_id}/scores", operation_id="record_scores")
def record_scores(round_id: RoundId, db: Database) -> RoundScores:
    """Record what a round's evaluations showed, and keep or roll back a new version."""
    found = read_round(db, round_id)
    counted = counted_evaluations(db)
    before = average_scores(counted, found.started_from, "held_out")
    version = found.started_from
    if found.stage == "first_evaluations":
        if problem := cant_compare(db, found, before):
            cut(db, round_id, problem)
        else:
            new = {"stage": "improving", "before": before and before.model_dump()}
            advance(db, round_id, ("first_evaluations",), **new)
    elif found.stage == "evaluating" and found.version and found.before:
        version = found.version
        scores = average_scores(counted, version, "held_out")
        if len(counted.get((version, "held_out"), [])) < NEEDED.count("held_out"):
            scores = None
        kept, why, after = verdict(found, found.before, scores)
        new = {"after": after and after.model_dump()}
        settle(db, round_id, version, kept, why, **new)
    else:
        raise HTTPException(409, refusal(found.stage, round_id))
    now_found = read_round(db, round_id)
    return RoundScores(
        kept=now_found.kept,
        why=now_found.why or now_found.ended_why,
        current_version=current_version(db),
        held_out_before=now_found.before,
        held_out_after=now_found.after,
        evaluation_after=average_scores(counted, version, "evaluation"),
    )


def cant_compare(db: Connection, found: Round, before: Scores | None) -> str | None:
    """Why the current version's scores won't do to compare a new one with."""
    if any(run.status != "finished" for run in found.evaluations):
        return f"Version {found.started_from} needs its first scores. {CUT_SHORT}"
    if still_needed(db, found.started_from):
        return (
            f"The judge graded nothing in one of version {found.started_from}'s "
            "evaluations, so there's nothing to compare a new version with. Start "
            "another round to run it again."
        )
    if before and (unknown := missing_from(before)):
        return f"Version {found.started_from} has no score for {named(unknown)}."
    return None


def verdict(
    found: Round, before: Scores, after: Scores | None
) -> tuple[bool, str, Scores | None]:
    """Our rule's verdict on the version a round tried, with the scores it goes by."""
    own = [run for run in found.evaluations if run.version == found.version]
    if len(own) < len(NEEDED) or any(run.status != "finished" for run in own):
        return False, CUT_SHORT, None
    if after is None:
        return False, UNGRADED, None
    settings = found.settings.model_dump()
    return *keep_or_roll_back(after, before, settings), after


@router.post("/rounds/{round_id}/model-calls", operation_id="record_improver_call")
def record_improver_call(
    round_id: RoundId, request: ImproverCallRequest, db: Statement
) -> ImproverCall:
    """Record one of the improver's model calls, even after a stop: it's paid for."""
    found = rounds.c.round_id == round_id
    row = add(db, improver_calls, found, rounds, **request.model_dump())
    if row is None:
        raise HTTPException(404, f"Round {round_id} not found")
    return ImproverCall(**row)


@router.post("/rounds/{round_id}/finish", operation_id="finish_round")
def finish_round(round_id: RoundId, db: Database) -> Round:
    """Finish a round; a version that it never evaluated is rolled back."""
    if version := on_trial(db, round_id):
        why = "The improver ended without evaluating it."
        settle(db, round_id, version, kept=False, why=why)
    ended = {"stage": "finished", "open": None, "ended_at": now()}
    advance(db, round_id, ("improving",), **ended)
    return read_round(db, round_id)


@router.post("/rounds/{round_id}/abandon", operation_id="abandon_round")
def abandon_round(round_id: RoundId, request: ReasonRequest, db: Database) -> Round:
    """Stop a round whose work failed, with the reason, unless it has already ended."""
    if read_round(db, round_id).stage in OPEN:
        cut(db, round_id, request.reason)
    return read_round(db, round_id)
