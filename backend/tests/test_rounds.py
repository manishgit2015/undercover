"""The improver's rounds, played out through the API as its service does."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import insert, update

from backend import judge
from backend.database import engine, rounds, runs
from backend.evaluations import labels
from backend.tests import played
from backend.tests.played import (
    CHANGE,
    SIZE,
    approve,
    begin,
    create,
    end,
    evaluate,
    few,
    get_round,
    improving,
    limit,
    plan,
    post,
    propose,
    propose_recipe,
    reject,
    trying,
    versions,
    work,
)
from backend.tests.sign_in import MARCUS, headers
from backend.tests.test_configurations import add_version
from backend.tests.test_evaluations import create as create_evaluation
from backend.tests.test_runs import create as create_dispatch
from backend.tests.test_runs import finish, spend
from backend.tests.test_settings import change as change_settings
from backend.tests.test_workflow import decide, fail, give_back, pay, start

pytestmark = pytest.mark.usefixtures("few")
__all__ = ["few"]


def results(client, round_id):
    return client.get(f"/api/rounds/{round_id}/results").json()


def test_a_round_from_start_to_finish(client):
    started = begin(client)
    assert (started["stage"], started["started_by"]) == (
        "first_evaluations",
        "Dana Whitfield",
    )
    round_id = started["round_id"]
    first = evaluate(client, round_id)
    assert (first["kept"], first["held_out_after"]) == (None, None)
    assert first["held_out_before"] == {
        "accuracy": pytest.approx(3 / SIZE),
        "grade": pytest.approx(1.9),
        "cost_per_claim": pytest.approx(0.001),
        "seconds_per_claim": pytest.approx(10),
    }
    change = propose(client, round_id)
    assert get_round(client, round_id)["stage"] == "change_waiting"
    approve(client, change)
    assert get_round(client, round_id)["stage"] == "improving"
    tried = evaluate(client, round_id, right=4)
    assert (tried["kept"], tried["current_version"]) == (True, 2)
    assert tried["why"] == "It improved accuracy by more than the noise."
    recipe = propose_recipe(client, round_id)
    assert get_round(client, round_id)["stage"] == "recipe_waiting"
    approve(client, recipe)
    ended = end(client, round_id)
    assert (ended["stage"], ended["version"], ended["new_recipe"]) == ("finished", 2, 2)
    assert ended["ended_at"]
    assert (ended["before"]["accuracy"], ended["after"]["accuracy"]) == (0.75, 1.0)
    assert [(e["version"], e["claim_set"]) for e in ended["evaluations"]] == [
        *((1, claim_set) for claim_set in played.SETS),
        *((2, claim_set) for claim_set in played.SETS),
    ]
    assert [(p["kind"], p["approved"]) for p in ended["proposals"]] == [
        ("change", True),
        ("recipe", True),
    ]
    assert client.get("/api/rounds").json() == [ended]


def test_a_version_that_isnt_better_is_rolled_back(client):
    round_id = trying(client)
    assert versions(client) == {1: True, 2: None}  # not in use while it's on trial
    assert played.current(client) == 1
    tried = evaluate(client, round_id)
    assert (tried["kept"], tried["current_version"]) == (False, 1)
    assert tried["why"] == "No measure improved by more than the noise."
    assert versions(client) == {1: True, 2: False}
    assert end(client, round_id)["kept"] is False


def _on_each_set(client, round_id, **right):
    """Run a round's evaluations with a number right on each set, and score them."""
    for claim_set in plan(client, round_id)["claim_sets"]:
        work(client, create(client, round_id, claim_set), right=right[claim_set])
    return post(client, f"/rounds/{round_id}/scores")


@pytest.mark.parametrize(
    ("before", "after", "kept"),
    [
        # Better only on the claims that the improver learns from.
        ({"evaluation": 1, "held_out": 3}, {"evaluation": 4, "held_out": 3}, False),
        # Better only on the held-out claims.
        ({"evaluation": 4, "held_out": 3}, {"evaluation": 3, "held_out": 4}, True),
    ],
)
def test_only_the_held_out_claims_decide(client, before, after, kept):
    round_id = begin(client)["round_id"]
    _on_each_set(client, round_id, **before)
    approve(client, propose(client, round_id))
    tried = _on_each_set(client, round_id, **after)
    assert tried["kept"] is kept
    shown = tried["held_out_before"], tried["held_out_after"]
    assert [scores["accuracy"] for scores in shown] == [
        before["held_out"] / SIZE,
        after["held_out"] / SIZE,
    ]


def _no_judge(state):
    raise OSError("The judge is unavailable")


@pytest.mark.parametrize("ungraded", [1, 2])
def test_a_version_needs_both_held_out_evaluations(client, monkeypatch, ungraded):
    round_id = trying(client)
    graded = judge.ask
    plan(client, round_id)
    work(client, create(client, round_id, "evaluation"), right=4)
    for number in (1, 2):
        lost = number == ungraded
        monkeypatch.setattr(judge, "ask", _no_judge if lost else graded)
        work(client, create(client, round_id), right=0 if lost else 4)
    tried = post(client, f"/rounds/{round_id}/scores")
    assert (tried["kept"], tried["current_version"]) == (False, 1)
    assert tried["why"].startswith("The judge graded nothing in one of its two")
    assert tried["held_out_after"] is None


def test_only_the_rounds_whole_evaluations_make_a_versions_scores(client):
    round_id = improving(client)
    before = client.get("/api/version-scores").json()
    assert before[0]["held_out"]["accuracy"] == 0.75
    work(client, create_evaluation(client, "held_out"), right=0)
    with engine().begin() as db:  # a tiny one, and one that was stopped
        tiny = db.execute(insert(runs).values(_run(tiny=True)).returning(runs.c.run_id))
        assert tiny.scalar_one()
        db.execute(insert(runs).values(_run(status="stopped", round_id=round_id)))
    assert client.get("/api/version-scores").json() == before
    assert results(client, round_id)["scores"]["held_out"] == before[0]["held_out"]


def _run(**changed):
    return {
        "kind": "evaluation",
        "agents": 1,
        "version": 1,
        "model": "openai/gpt-6-luna",
        "reasoning_effort": "low",
        "claim_set": "held_out",
        "tiny": False,
        "status": "finished",
        "started_at": "2026-12-28T10:00:00+00:00",
        "round_id": 1,
    } | changed


def test_the_first_evaluations_run_only_what_is_missing(client):
    first = begin(client)["round_id"]
    assert plan(client, first)["claim_sets"] == list(played.SETS)
    work(client, create(client, first, "held_out"))
    post(client, f"/rounds/{first}/stop")
    second = begin(client)["round_id"]
    assert plan(client, second)["claim_sets"] == ["evaluation", "held_out"]
    for claim_set in ("evaluation", "held_out"):
        work(client, create(client, second, claim_set))
    post(client, f"/rounds/{second}/scores")
    end(client, second)
    third = begin(client)["round_id"]
    assert plan(client, third) == {"claim_sets": [], "refused": None}
    assert post(client, f"/rounds/{third}/scores")["held_out_before"]["accuracy"]
    assert get_round(client, third)["stage"] == "improving"


def test_an_evaluation_without_a_grade_doesnt_count(client, monkeypatch):
    monkeypatch.setattr(judge, "ask", _no_judge)
    round_id = begin(client)["round_id"]
    showed = evaluate(client, round_id)
    assert showed["why"].startswith("The judge graded nothing in one of version 1's")
    assert get_round(client, round_id)["stage"] == "stopped"
    assert plan(client, begin(client)["round_id"])["claim_sets"] == list(played.SETS)


def test_the_improver_reads_everything_it_works_from(client, few):
    first = trying(client)
    evaluate(client, first)
    end(client, first)
    second = improving(client)
    reject(client, propose(client, second))
    end(client, second)
    round_id = improving(client)
    read = results(client, round_id)
    current = client.get("/api/configurations/current").json()
    for name in ("instructions", "model", "reasoning_effort"):
        assert read[name] == current[name]
    assert read["current_version"] == 1
    assert read["scores"]["evaluation"]["accuracy"] == 0.75
    [wrong] = read["evaluation_set"]["wrong"]
    assert wrong["claim_id"] == few["evaluation"][3]
    assert wrong["summary"]
    assert wrong["agent"] == {
        "decision": "decline",
        "payout": 0,
        "reason": "The delay was covered.",
        "section": "Section 3, Trip Delay",
    }
    assert wrong["handler"] == {
        "decision": "approve",
        "payout": 100,
        "reason": f"The handler's reason on {few['evaluation'][3]}",
        "reference": "Section 3",
    }
    assert wrong["judge"]["letter"] == "B"
    right = [
        claim["claim_id"] for claim in read["evaluation_set"]["explained_least_well"]
    ]
    assert sorted(right) == few["evaluation"][:3]
    rejected, tried = read["earlier_rounds"]
    assert (rejected["round_id"], rejected["rejections"]) == (second, ["Too long"])
    assert (rejected["version"], rejected["kept"]) == (None, None)
    assert (tried["version"], tried["kept"], tried["reason"]) == (
        2,
        False,
        CHANGE["reason"],
    )
    assert tried["held_out_before"]["accuracy"] == 0.75
    settings = client.get("/api/settings").json()["current"]
    assert read["objectives_on_the_held_out_set"] == settings["objectives"]
    assert (read["noise"], read["tolerance"]) == (
        settings["noise"],
        settings["tolerance"],
    )
    assert "at least one measure improves by more than its noise" in read["rule"]
    assert read["models_allowed"] == client.get("/api/settings").json()["models"]
    assert 0 < read["budget_left"] == settings["spending_limit"]


def test_the_right_answers_with_the_lowest_grades_are_read(client, monkeypatch):
    graded = judge.ask

    def ask(state):
        last = state["handler"]["reason"][-1]
        return graded(state).model_copy(update={"score": int(last) / 5})

    monkeypatch.setattr(judge, "ask", ask)
    round_id = improving(client, right=4)
    claims = results(client, round_id)["evaluation_set"]["explained_least_well"]
    scores = [claim["judge"]["score"] for claim in claims]
    assert scores == sorted(scores)


def test_of_the_held_out_set_the_improver_reads_only_the_scores(client, few):
    """With every label in the set changed, nothing it reads changes but the scores."""
    round_id = improving(client)
    before = client.get(f"/api/rounds/{round_id}/results")
    assert not any(claim_id in before.text for claim_id in few["held_out"])
    with engine().begin() as db:
        held_out = labels.c.claim_set == "held_out"
        db.execute(
            update(labels)
            .where(held_out)
            .values(decision="decline", payout=0, reason="Changed", reference="None")
        )
    after = results(client, round_id)
    read = before.json()
    assert after["scores"].pop("held_out") != read["scores"].pop("held_out")
    assert after == read


def test_a_version_that_hasnt_been_evaluated_has_nothing_to_read(client):
    round_id = begin(client)["round_id"]
    response = client.get(f"/api/rounds/{round_id}/results")
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "Version 1 hasn't been evaluated yet",
    )
    assert client.get("/api/rounds/99/results").status_code == 404


def test_a_proposal_changes_nothing_until_its_approved(client):
    round_id = improving(client)
    before = client.get("/api/configurations").json()
    recipes = client.get("/api/recipes").json()
    change = propose(client, round_id, model="google/gemini-3.5-flash-lite")
    shown = client.get(f"/api/proposals/{change['proposal_id']}").json()
    assert shown == change
    assert (shown["approved"], shown["recipe"]) == (None, None)
    change_shown = shown["change"]
    assert change_shown["model_before"] == "openai/gpt-6-luna"
    assert change_shown["model_after"] == "google/gemini-3.5-flash-lite"
    assert change_shown["based_on"] == 1
    assert client.get("/api/configurations").json() == before
    refused = client.post(f"/api/rounds/{round_id}/begin-evaluations")
    assert refused.status_code == 409  # there's no version to evaluate yet
    rejected = reject(client, change)
    assert (rejected["approved"], rejected["rejection"]) == (False, "Too long")
    assert rejected["decided_by"] == "Dana Whitfield"
    assert client.get("/api/configurations").json() == before
    assert get_round(client, round_id)["stage"] == "improving"
    approve(client, propose(client, round_id))
    [saved] = [
        found
        for found in client.get("/api/configurations").json()
        if found["version"] == 2
    ]
    assert (saved["reason"], saved["based_on"], saved["round_id"]) == (
        CHANGE["reason"],
        1,
        round_id,
    )
    assert saved["approved_by"] == "Dana Whitfield"
    evaluate(client, round_id)
    recipe = propose_recipe(client, round_id)
    assert (recipe["change"], recipe["recipe"]["based_on"]) == (None, 1)
    assert client.get("/api/recipes").json() == recipes
    reject(client, recipe)
    assert client.get("/api/recipes").json() == recipes


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"model": "openai/gpt-7"}, "openai/gpt-7 at low isn't allowed."),
        ({"reasoning_effort": "high"}, "openai/gpt-6-luna at high isn't allowed."),
        ({"instructions": "Approve CLM-1001."}, "A proposal can't name a claim"),
        ({"instructions": "Decline clm 1001."}, "A proposal can't name a claim"),
        ({"reason": "It got CLM-2004-3 wrong"}, "A proposal can't name a claim"),
        ({"instructions": "Approve CLM\u20111001."}, "A proposal can't name a claim"),
        ({"instructions": "Approve CLM \u2013 1001."}, "A proposal can't name a claim"),
        ({"instructions": "Approve CLM #1001."}, "A proposal can't name a claim"),
        ({"instructions": "Approve claim 1001."}, "A proposal can't name a claim"),
        ({"instructions": "Approve Claim no. 1001."}, "A proposal can't name a claim"),
        ({"instructions": "Not claims #1001, #2."}, "A proposal can't name a claim"),
        ({"instructions": "See claim no.: #1001."}, "A proposal can't name a claim"),
        ({"instructions": "See claim ref. 1001."}, "A proposal can't name a claim"),
    ],
)
def test_a_proposal_that_isnt_allowed_goes_back(client, change, why):
    round_id = improving(client)
    assert propose(client, round_id, 422, **change)["detail"].startswith(why)
    found = get_round(client, round_id)
    assert (found["stage"], found["proposals"]) == ("improving", [])


@pytest.mark.parametrize(
    "instructions",
    [
        "Refer a claim $1000 or more over the limit.",
        "Count the customer's claims 24 months back.",
        "A claim of 1,500.00 needs a receipt for each item.",
        "For a claim, 1000 dollars or more needs a sign-off.",
        "Claims: 2026 policy year.",
        "Read the claim (2026) and its policy.",
        "Claims 2026 onwards, and claims 1000 dollars or more.",
        "A claim of $1001, 1,001 or 1001.50 dollars.",
        "A claim of $ 1001, $1001.50, 1,001.50 or 1,001,250 dollars.",
        "Policy POL-2001 and 10010 others.",
    ],
)
def test_a_proposal_may_have_other_numbers(client, instructions):
    round_id = improving(client)
    assert propose(client, round_id, instructions=instructions)


@pytest.mark.parametrize(
    "written",
    [
        "claim **1001**",
        "claim `1001`",
        'claim "1001"',
        "claim (1001)",
        "claim [1001]",
        "claim: 1001",
        "claim, 1001",
        "claim id is 1001",
        "claim1001",
        "_1001_",
        "the 1001 claim",
        "1001 and 1002.",
        "claims 1001,1002,1003",
        "[1001,1002]",
        "claims 7,1001",
        "claims 1,250,1001",
        "1001.1002",
        "1.1001",
        "1001/1002",
    ],
)
def test_a_claims_number_is_refused_however_its_written(client, written):
    round_id = improving(client)
    refused = propose(client, round_id, 422, instructions=f"Approve {written}")
    assert refused["detail"].endswith('Take out "1001".')
    refused = propose_recipe(client, round_id, 422, recipe=f"Look at {written}")
    assert refused["detail"].endswith('Take out "1001".')


def test_a_refusal_quotes_what_looks_like_a_claim(client):
    round_id = improving(client)
    refused = propose(client, round_id, 422, instructions="Pay\nCLM  #1001 now.")
    assert refused["detail"].endswith('Take out "CLM #1001".')


def test_a_proposal_has_to_change_something(client):
    round_id = improving(client)
    current = client.get("/api/configurations/current").json()
    same = {name: current[name] for name in ("instructions", "model")}
    refused = propose(client, round_id, 422, **same)
    assert refused["detail"] == "That changes nothing in the current version."
    recipe = client.get("/api/recipes").json()[0]["recipe"]
    refused = propose_recipe(client, round_id, 422, recipe=recipe)
    assert refused["detail"] == "That changes nothing in the recipe."
    refused = propose_recipe(client, round_id, 422, recipe="Start with CLM-1003.")
    assert refused["detail"].startswith("A proposal can't name a claim")


def test_a_round_tries_one_version_and_one_recipe(client):
    round_id = trying(client)
    waiting = propose_recipe(client, round_id, 422)
    assert waiting["detail"] == "Evaluate version 2 first."
    evaluate(client, round_id)
    second = propose(client, round_id, 422, instructions="Another")
    assert second["detail"].startswith("This round has already tried version 2")
    assert client.post(f"/api/rounds/{round_id}/begin-evaluations").status_code == 409
    approve(client, propose_recipe(client, round_id))
    again = propose_recipe(client, round_id, 422, recipe="2. Think.")
    assert again["detail"].startswith("This round has already changed the recipe")


def test_a_round_waits_for_one_proposal_at_a_time(client):
    round_id = improving(client)
    propose(client, round_id)
    second = propose_recipe(client, round_id, 409)
    assert second["detail"] == f"Round {round_id} is waiting for a handler"
    post(client, f"/rounds/{round_id}/finish", status=409)
    assert len(get_round(client, round_id)["proposals"]) == 1


def test_an_estimate_for_a_model_that_has_run(client):
    """12 claims at the highest average of any run on the model."""
    round_id = improving(client, cost=0.002)
    work(client, create_evaluation(client), cost=0.005)  # the scoreboard's count too
    approve(client, propose(client, round_id))
    # Three evaluations of four claims, at half a cent each.
    limit(get_round(client, round_id)["cost"]["total"] + 12 * 0.005 - 0.01)
    planned = plan(client, round_id)
    assert planned["claim_sets"] == []
    assert planned["refused"].startswith("Its evaluations could cost about $0.06, and")
    found = get_round(client, round_id)
    assert (found["stage"], found["kept"], found["why"]) == (
        "improving",
        False,
        planned["refused"],
    )
    assert versions(client) == {1: True, 2: False}


def test_an_estimate_for_a_model_that_hasnt_run(client):
    """The current model's cost, times the larger of the two price ratios."""
    models = {m["model"]: m for m in client.get("/api/settings").json()["models"]}
    old = models["openai/gpt-6-luna"]
    new = models["google/gemini-3.5-flash-lite"]
    ratio = max(
        new["input_price"] / old["input_price"],
        new["output_price"] / old["output_price"],
    )
    assert ratio > 1
    round_id = improving(client, cost=0.01)
    effort = new["reasoning_efforts"][0]
    approve(
        client,
        propose(client, round_id, model=new["model"], reasoning_effort=effort),
    )
    spent = get_round(client, round_id)["cost"]["total"]
    estimate = 12 * 0.01 * ratio
    limit(spent + estimate + 0.01)
    planned = plan(client, round_id)
    assert planned == {"claim_sets": list(played.SETS), "refused": None}
    # Put back to the moment before, with a cent less to spend.
    limit(spent + estimate - 0.01)
    with engine().begin() as db:
        db.execute(update(rounds).values(stage="improving"))
    assert plan(client, round_id)["refused"]


def test_a_first_evaluation_that_cant_be_afforded_stops_the_round(client):
    work(client, create_evaluation(client), cost=0.1)
    limit(1.0)
    round_id = begin(client)["round_id"]
    planned = plan(client, round_id)
    assert planned["refused"].startswith("Its evaluations could cost about $1.20")
    found = get_round(client, round_id)
    assert found["stage"] == "stopped"
    assert found["ended_why"].startswith("Version 1 needs its first scores.")
    begin(client)  # and another can start


def test_no_claim_starts_once_the_limit_is_spent(client):
    round_id = trying(client)
    plan(client, round_id)
    evaluation = create(client, round_id, "evaluation")
    first, second, *_ = evaluation["claim_ids"]
    limit(0.1)
    assert start(client, first).status_code == 200
    spend(client, first, evaluation["run_id"], 10, 0.1)
    refused = start(client, second)
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        f"Claim {second} can't start, because its round has spent its limit",
    )
    # The claim in hand is finished, and the queue's claims are worked as before.
    assert decide(client, first, "approve", 100.0).status_code == 200
    assert start(client, "CLM-1001").status_code == 200
    assert finish(client, evaluation["run_id"]).json()["status"] == "stopped"
    tried = post(client, f"/rounds/{round_id}/scores")
    assert tried["kept"] is False
    assert tried["why"].startswith("Its evaluations stopped partway")
    assert versions(client) == {1: True, 2: False}


def test_first_evaluations_cut_short_stop_the_round(client):
    round_id = begin(client)["round_id"]
    plan(client, round_id)
    evaluation = create(client, round_id, "evaluation")
    limit(0.0)
    assert start(client, evaluation["claim_ids"][0]).status_code == 409
    assert finish(client, evaluation["run_id"]).json()["status"] == "stopped"
    showed = post(client, f"/rounds/{round_id}/scores")
    assert "the round had spent its limit" in showed["why"]
    assert get_round(client, round_id)["stage"] == "stopped"


def _first(client):
    round_id = begin(client)["round_id"]
    plan(client, round_id)
    create(client, round_id)
    return round_id


def _change_waiting(client):
    round_id = improving(client)
    propose(client, round_id)
    return round_id


def _evaluating(client):
    round_id = trying(client)
    plan(client, round_id)
    create(client, round_id)
    return round_id


def _recipe_waiting(client):
    round_id = trying(client)
    evaluate(client, round_id, right=4)
    propose_recipe(client, round_id)
    return round_id


@pytest.mark.parametrize(
    ("reach", "stage", "after"),
    [
        (_first, "first_evaluations", {1: True}),
        (improving, "improving", {1: True}),
        (_change_waiting, "change_waiting", {1: True}),
        (_evaluating, "evaluating", {1: True, 2: False}),
        # A version it has already kept stays.
        (_recipe_waiting, "recipe_waiting", {1: True, 2: True}),
    ],
)
def test_a_round_can_be_stopped_at_each_stage(client, reach, stage, after):
    round_id = reach(client)
    assert get_round(client, round_id)["stage"] == stage
    stopped = post(client, f"/rounds/{round_id}/stop")
    assert (stopped["stage"], stopped["stopped_by"]) == ("stopped", "Dana Whitfield")
    assert stopped["ended_why"] == "Dana Whitfield stopped it."
    assert versions(client) == after
    assert "running" not in [e["status"] for e in stopped["evaluations"]]
    # It refuses everything after that, and a round can start.
    for path, body in {
        "begin-evaluations": None,
        "evaluations": {"claim_set": "held_out"},
        "scores": None,
        "finish": None,
        "stop": None,
        "recipe-proposals": {"recipe": "1. Read.", "reason": "Shorter"},
    }.items():
        response = client.post(f"/api/rounds/{round_id}/{path}", json=body)
        assert response.status_code in (409, 422), path
    if stopped["proposals"] and stopped["proposals"][-1]["approved"] is None:
        assert approve(client, stopped["proposals"][-1], status=409)["detail"] == (
            f"Round {round_id} was stopped"
        )
        [*_, last] = get_round(client, round_id)["proposals"]
        assert last["approved"] is None
    assert get_round(client, round_id) == stopped
    assert versions(client) == after
    begin(client)


def test_no_work_goes_on_with_a_copy_once_its_round_is_stopped(client):
    round_id = trying(client)
    plan(client, round_id)
    evaluation = create(client, round_id, "evaluation")
    first, second, third, _ = evaluation["claim_ids"]
    start(client, first)
    start(client, third)
    decide(client, third, "approve", 100.0)
    work_id = post(client, f"/claims/{first}/work", {"run_id": evaluation["run_id"]})
    before = post(client, f"/rounds/{round_id}/stop")
    ended = f"is a copy, and its evaluation in round {round_id} has ended"
    step = {"kind": "message", "content": "Late"}
    for response in (
        start(client, second),
        client.post(f"/api/claims/{first}/steps", json=step),
        decide(client, first, "approve", 100.0),
        give_back(client, first),
        fail(client, first),
        pay(client, third, 100.0),
    ):
        assert response.status_code == 409
        assert response.json()["detail"].endswith(ended)
    # What the last call cost is still recorded, because it's been paid for.
    call = {"input_tokens": 9, "output_tokens": 9, "cost": 0.25, "seconds": 1}
    post(client, f"/work/{work_id['work_id']}/model-calls", call)
    call.pop("seconds")
    post(client, f"/rounds/{round_id}/model-calls", call)
    cost = get_round(client, round_id)["cost"]
    assert cost["evaluations"] == pytest.approx(before["cost"]["evaluations"] + 0.25)
    assert cost["improver"] == pytest.approx(before["cost"]["improver"] + 0.25)


def test_a_round_keeps_the_settings_it_started_with(client):
    round_id = trying(client)
    noise = client.get("/api/settings").json()["current"]["noise"]
    body = {"noise": noise | {"accuracy": 0.9}, "agents": 3, "spending_limit": 0.5}
    assert change_settings(client, **body).status_code == 200
    found = get_round(client, round_id)
    assert (found["settings"]["settings_id"], found["settings"]["agents"]) != (2, 3)
    assert results(client, round_id)["noise"] == noise
    plan(client, round_id)
    assert create(client, round_id)["agents"] == found["settings"]["agents"]
    post(client, f"/rounds/{round_id}/stop")
    assert begin(client)["settings"]["agents"] == 3


def test_a_working_round_is_stopped_when_the_service_starts_again(client):
    for reach in (_first, improving, _evaluating):
        round_id = reach(client)
        post(client, "/runs/stop")
        found = get_round(client, round_id)
        assert found["stage"] == "stopped"
        assert found["ended_why"].startswith("The agent's service stopped while")
    assert None not in versions(client).values()


@pytest.mark.parametrize("reach", [_change_waiting, _recipe_waiting])
def test_a_waiting_round_is_left_alone_when_the_service_starts_again(client, reach):
    round_id = reach(client)
    before = get_round(client, round_id)
    post(client, "/runs/stop")
    assert get_round(client, round_id) == before
    approve(client, before["proposals"][-1])


def test_a_dispatch_can_run_while_a_round_waits(client):
    round_id = _change_waiting(client)
    run_id = create_dispatch(client).json()["run_id"]
    finish(client, run_id)
    assert get_round(client, round_id)["stage"] == "change_waiting"


def test_two_starts_at_once_give_one_round(client):
    body = {"handler_id": "HND-01", "thread_id": "t"}
    with ThreadPoolExecutor(2) as pool:
        asked = [pool.submit(client.post, "/api/rounds", json=body) for _ in range(2)]
    codes = sorted(response.result().status_code for response in asked)
    assert codes == [200, 409]
    assert len(client.get("/api/rounds").json()) == 1
    assert begin(client, status=409)["detail"] == "Round 1 is still open"


def test_the_database_allows_one_open_round(client, monkeypatch):
    """Even when both starts look before either has written."""
    begin(client)
    monkeypatch.setattr("backend.improving.open_round", lambda db: None)
    refused = begin(client, status=409)
    assert refused["detail"] == "Another round has just started"


def test_an_approval_sent_twice_or_twice_at_once_counts_once(client):
    round_id = improving(client)
    proposal = propose(client, round_id)
    path = f"/api/proposals/{proposal['proposal_id']}/decision"
    body = {"approved": True, "reason": None, "handler_id": "HND-01"}
    with ThreadPoolExecutor(2) as pool:
        asked = [pool.submit(client.post, path, json=body) for _ in range(2)]
    codes = sorted(response.result().status_code for response in asked)
    assert codes == [200, 409]
    again = reject(client, proposal, status=409)
    assert again["detail"].endswith("has already been decided")
    assert versions(client) == {1: True, 2: None}


def test_a_version_that_was_never_evaluated_is_rolled_back(client):
    round_id = trying(client)
    ended = end(client, round_id)
    assert (ended["stage"], ended["kept"], ended["why"]) == (
        "finished",
        False,
        "The improver ended without evaluating it.",
    )
    assert versions(client) == {1: True, 2: False}


def test_a_round_that_proposes_nothing_finishes(client):
    ended = end(client, improving(client))
    assert (ended["stage"], ended["version"], ended["kept"]) == ("finished", None, None)
    assert versions(client) == {1: True}


def test_a_round_whose_work_failed_is_stopped_with_the_reason(client):
    round_id = trying(client)
    body = {"reason": "The model is unavailable"}
    stopped = post(client, f"/rounds/{round_id}/abandon", body)
    assert (stopped["stage"], stopped["ended_why"]) == ("stopped", body["reason"])
    assert post(client, f"/rounds/{round_id}/abandon", {"reason": "Again"}) == stopped
    assert versions(client) == {1: True, 2: False}


def test_what_a_round_cost_adds_up(client):
    round_id = trying(client)
    for cost in (0.01, 0.02, None):
        call = {"input_tokens": 900, "output_tokens": 90, "cost": cost}
        post(client, f"/rounds/{round_id}/model-calls", call)
    evaluate(client, round_id, cost=0.003)
    # Three evaluations of four claims at $0.001, then three at $0.003, each graded for
    # $0.0001. The scoreboard's evaluation and the queue's claims are none of it.
    work(client, create_evaluation(client), cost=1.0)
    cost = get_round(client, round_id)["cost"]
    assert cost == {
        "improver": pytest.approx(0.03),
        "evaluations": pytest.approx(0.048),
        "judge": pytest.approx(0.0024),
        "total": pytest.approx(0.0804),
    }
    left = results(client, round_id)["budget_left"]
    limit_now = get_round(client, round_id)["settings"]["spending_limit"]
    assert left == pytest.approx(limit_now - 0.0804)


def test_only_a_senior_handlers_decision_is_recorded(client):
    assert begin(client, "HND-02", 403)["detail"] == "HND-02 can't change the agent"
    round_id = _change_waiting(client)
    [proposal] = get_round(client, round_id)["proposals"]
    approve(client, proposal, "HND-02", 403)
    approve(client, proposal, "HND-99", 403)
    [after] = get_round(client, round_id)["proposals"]
    assert after == proposal


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/rounds/start", None),
        ("/rounds/{round_id}/stop", None),
        ("/proposals/1/decide", {"approved": True, "reason": None}),
        ("/proposals/1/decide", {"approved": False, "reason": "Too long"}),
    ],
)
def test_marcus_cant_change_the_agent(client, asked_service, path, body):
    round_id = _change_waiting(client)
    before = get_round(client, round_id)
    url = f"/api{path.format(round_id=round_id)}"
    refused = client.post(url, json=body, headers=headers(MARCUS))
    assert refused.status_code == 403
    assert refused.json()["detail"].startswith("Marcus Oyelaran can't do this.")
    assert get_round(client, round_id) == before
    assert asked_service == []


@pytest.fixture
def asked_service(monkeypatch):
    """What the agent's service is asked for."""
    calls = []
    monkeypatch.setattr(
        "backend.agent_service.start", lambda path, body: calls.append((path, body))
    )
    return calls


def test_the_handlers_own_id_goes_with_what_they_ask_for(client, asked_service):
    assert client.post("/api/rounds/start").status_code == 202
    rejection = {"approved": False, "reason": "Too long"}
    decided = client.post("/api/proposals/7/decide", json=rejection)
    assert decided.status_code == 202
    assert asked_service == [
        ("/rounds", {"handler_id": "HND-01"}),
        ("/proposals/7/decision", {"handler_id": "HND-01", **rejection}),
    ]


@pytest.mark.parametrize(
    "body",
    [
        {"approved": False, "reason": None},
        {"approved": False, "reason": "  "},
        {"approved": True, "reason": "Good"},
    ],
)
def test_a_rejection_needs_a_reason_and_an_approval_has_none(client, body):
    assert client.post("/api/proposals/1/decide", json=body).status_code == 422


def test_unknown_rounds_and_proposals(client):
    call = {"input_tokens": 1, "output_tokens": 1, "cost": None}
    assert client.get("/api/rounds/9").status_code == 404
    assert client.get("/api/proposals/9").status_code == 404
    for path, body in (
        ("/rounds/9/stop", None),
        ("/rounds/9/evaluations", {"claim_set": "held_out"}),
        ("/rounds/9/model-calls", call),
    ):
        post(client, path, body, 404)
    approve(client, {"proposal_id": 9}, status=404)


def test_only_a_round_changes_the_version_in_use(client):
    """A version still on trial is never the one a dispatch works with."""
    round_id = trying(client)
    run = create_dispatch(client).json()
    assert run["version"] == 1
    finish(client, run["run_id"])
    evaluate(client, round_id, right=4)
    assert create_dispatch(client).json()["version"] == 2
    assert add_version(kept=False) == 3
    assert create_dispatch(client).json()["version"] == 2
