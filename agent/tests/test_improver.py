"""The improver's rounds, worked by the agent's service: its tools, its pauses, its
limits, and what a stop or a restart does to it. Both models are stubs."""

import re
import threading
from collections.abc import Callable
from itertools import count
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from agent import checkpoints, dispatcher, graph, improver, main, service, tracing
from agent.tests.swarm import SwarmModel
from agent.tests.swarm import decide as decision
from agent.tests.test_agent import StubModel
from agent.tests.test_service import agent, exits, finish_runs, real_lock
from agent.tests.test_tracing import Recorder
from agent.tools import tools_for
from backend import agent_service
from backend.tests.played import (
    CHANGE,
    SETS,
    current,
    few,
    get_round,
    limit,
    post,
    versions,
)

__all__ = ["agent", "exits", "few", "real_lock"]
pytestmark = pytest.mark.usefixtures("few")
AGENT = Path(main.__file__).parent
DANA = {"handler_id": "HND-01"}
RECIPE = {"recipe": "1. Read, then think.", "reason": "It fixed one mistake at a time"}
numbers = count(1)


def priced(message: AIMessage, cost: float) -> AIMessage:
    message.response_metadata = {"token_usage": {"cost": cost}}
    message.usage_metadata = {
        "input_tokens": 100,
        "output_tokens": 20,
        "total_tokens": 120,
    }
    return message


def use(*calls: tuple[str, dict[str, Any]]) -> AIMessage:
    """A reply from the improver that uses these tools, for a cent."""
    asked = [
        {"name": name, "args": args, "id": f"use-{next(numbers)}"}
        for name, args in calls
    ]
    return priced(AIMessage(content="", tool_calls=asked), 0.01)


def change(**changes: str) -> AIMessage:
    return use(("propose_change", CHANGE | changes))


READ = ("read_results", {})
EVALUATE = ("run_evaluation", {})


def done() -> AIMessage:
    return priced(AIMessage(content="I shortened the instructions."), 0.01)


def whole_round() -> list[AIMessage]:
    """The improver's part in a round that tries a change and a recipe."""
    return [
        use(READ),
        change(),
        use(EVALUATE),
        use(("propose_recipe", RECIPE)),
        done(),
    ]


class ImproverModel(StubModel):
    """The improver's model, which also keeps how it was called."""

    settings: list[dict[str, Any]] = []
    on_call: Callable[[], None] = lambda: None

    def bind_tools(self, tools, **kwargs):
        self.settings.append({"tools": [tool.name for tool in tools], **kwargs})
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.on_call()
        return super()._generate(messages, stop, run_manager, **kwargs)


@pytest.fixture
def think(monkeypatch):
    """Give the improver its script, and return its model."""

    def script(*replies: AIMessage) -> ImproverModel:
        model = ImproverModel(messages=iter(replies))
        monkeypatch.setattr(improver, "model", lambda: model)
        return model

    return script


@pytest.fixture(autouse=True)
def claim_agents(monkeypatch, few):
    """Claim agents that get three of a set's four claims right with version 1, and
    all four with a later one. Each claim costs $0.002 and no time."""
    model = SwarmModel()
    last = {found[-1] for found in few.values()}

    def answer(claim_id):
        source, _, run_id = claim_id.rpartition("-")
        wrong = int(run_id) <= len(SETS) and source in last
        script = decision() if wrong else decision("approve", 100.0)
        model.scripts.setdefault(claim_id, [priced(reply, 0.001) for reply in script])

    model.on_call = answer
    monkeypatch.setattr(main, "model", lambda *_: model)
    monkeypatch.setattr(graph, "clock", lambda: 0.0)
    monkeypatch.setattr(dispatcher, "FIRST_WAIT", 0.01)
    monkeypatch.setattr(improver, "RETRY_DELAY", 0)
    return model


def begin(agent) -> int:
    """Start a round, and wait until it needs a handler or ends."""
    response = agent.post("/rounds", json=DANA)
    assert response.status_code == 202, response.text
    finish_runs()
    return response.json()["round_id"]


def send(agent, proposal_id, reason=None):
    """Send a handler's approval, or their rejection when it has a reason."""
    body = DANA | {"approved": reason is None, "reason": reason}
    return agent.post(f"/proposals/{proposal_id}/decision", json=body)


def decide(agent, client, round_id, reason=None):
    """Decide the proposal that a round waits on, and wait for what follows."""
    [*_, waiting] = get_round(client, round_id)["proposals"]
    assert waiting["approved"] is None
    response = send(agent, waiting["proposal_id"], reason)
    assert response.status_code == 202, response.text
    finish_runs()


def told(model) -> list[str]:
    """What the improver's tools have answered, by its last call."""
    prompt: list[BaseMessage] = model.prompts[-1]
    return [message.text for message in prompt if isinstance(message, ToolMessage)]


def saved():
    return list(checkpoints.memory.list(None))


def test_a_round_from_start_to_finish(client, agent, think):
    model = think(*whole_round())
    round_id = begin(agent)
    found = get_round(client, round_id)
    assert (found["stage"], found["proposals"][0]["reason"]) == (
        "change_waiting",
        CHANGE["reason"],
    )
    assert versions(client) == {1: True}
    decide(agent, client, round_id)
    found = get_round(client, round_id)
    assert (found["stage"], found["kept"]) == ("recipe_waiting", True)
    assert versions(client) == {1: True, 2: True}
    decide(agent, client, round_id)
    ended = get_round(client, round_id)
    assert (ended["stage"], ended["new_recipe"]) == ("finished", 2)
    assert client.get("/api/recipes").json()[0]["recipe"] == RECIPE["recipe"]
    results, saved_as, tried, recipe = told(model)
    assert '"current_version": 1' in results
    assert saved_as.startswith("Approved, and saved as version 2")
    assert '"kept": true' in tried
    assert recipe == "Approved. The next round follows it."
    # Five calls at a cent, and two calls on each of 24 claims at $0.001, with the
    # judge at $0.0001 for each claim.
    assert ended["cost"] == {
        "improver": pytest.approx(0.05),
        "evaluations": pytest.approx(0.048),
        "judge": pytest.approx(0.0024),
        "total": pytest.approx(0.1004),
    }
    assert saved() == []  # its progress is forgotten once it ends


def test_the_improver_follows_the_rounds_recipe_inside_its_goals(client, agent, think):
    model = think(done())
    begin(agent)
    system, first = model.prompts[0]
    recipe = client.get("/api/recipes").json()[0]["recipe"]
    assert f"<recipe>\n{recipe.strip()}\n</recipe>" in system.text
    assert "It never names a claim" in system.text
    assert first.text == improver.FIRST_MESSAGE


def test_the_improvers_tools_are_exactly_its_four(agent, think):
    model = think(done())
    begin(agent)
    [settings] = model.settings
    assert settings["tools"] == [
        "read_results",
        "propose_change",
        "run_evaluation",
        "propose_recipe",
    ]
    assert settings["parallel_tool_calls"] is False


def test_the_improver_uses_its_own_model_or_the_free_one(monkeypatch):
    asked = []
    monkeypatch.setattr(main, "model", lambda *args: asked.append(args))
    improver.model()
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    improver.model()
    assert asked == [("openai/gpt-6-luna", "medium"), ("openrouter/free", "default")]


def test_only_the_improver_reaches_the_scores():
    """No other part of the agent can call the operations that give them (D-21)."""
    for path in AGENT.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        if path.name != "improver_client.py":
            assert not re.search("/api/(rounds|proposals|version-scores)", source), path
        if path.name not in ("improver.py", "service.py"):
            assert not re.search(r"import.*\bimprover", source), path


def test_the_claim_agent_has_none_of_the_improvers_tools():
    names = {tool.name for tool in tools_for("CLM-1001")}
    assert names.isdisjoint(tool.name for tool in improver.tools_for(1))


def test_an_evaluation_with_nothing_to_test_is_refused(client, agent, think):
    model = think(use(EVALUATE), done())
    ended = get_round(client, begin(agent))
    assert ended["stage"] == "finished"
    assert told(model) == [
        "There's no new version to evaluate. Propose a change first."
    ]


def test_a_second_round_evaluates_only_what_is_missing(client, agent, think):
    think(done(), done())
    first, second = begin(agent), begin(agent)
    runs = [len(get_round(client, r)["evaluations"]) for r in (first, second)]
    assert runs == [3, 0]


def test_a_rejection_reaches_the_improver_which_proposes_again(client, agent, think):
    model = think(use(READ), change(), change(instructions="Shorter."), done())
    round_id = begin(agent)
    decide(agent, client, round_id, reason="It drops the rule on hotels")
    assert "It drops the rule on hotels" in told(model)[-1]
    found = get_round(client, round_id)
    assert found["stage"] == "change_waiting"
    assert [p["approved"] for p in found["proposals"]] == [False, None]
    assert found["proposals"][0]["rejection"] == "It drops the rule on hotels"
    assert versions(client) == {1: True}


@pytest.mark.parametrize(
    ("bad", "why"),
    [
        ({"model": "openai/gpt-7"}, "openai/gpt-7 at low isn't allowed"),
        ({"reasoning_effort": "high"}, "openai/gpt-6-luna at high isn't allowed"),
        ({"instructions": "Approve CLM-1001."}, "A proposal can't name a claim"),
        ({"instructions": ""}, "at least 1 character"),
    ],
)
def test_a_proposal_that_isnt_allowed_never_reaches_a_handler(
    client, agent, think, bad, why
):
    model = think(change(**bad), change(), done())
    round_id = begin(agent)
    [answer] = told(model)
    assert why in answer
    assert "User rejected" not in answer  # no handler did
    [proposal] = get_round(client, round_id)["proposals"]
    assert proposal["approved"] is None


def test_two_proposals_in_one_reply_are_one(client, agent, think):
    """The improver is told to use one tool at a time, whether or not it does."""
    both = use(("propose_change", CHANGE), ("propose_recipe", RECIPE))
    think(both, done())
    round_id = begin(agent)
    assert len(get_round(client, round_id)["proposals"]) == 1
    decide(agent, client, round_id, reason="No")
    assert get_round(client, round_id)["stage"] == "finished"


def test_a_round_that_proposes_nothing_finishes(client, agent, think):
    think(use(READ), done())
    ended = get_round(client, begin(agent))
    assert (ended["stage"], ended["version"], ended["kept"]) == ("finished", None, None)


def test_a_version_the_improver_never_evaluates_is_rolled_back(client, agent, think):
    think(change(), done())
    round_id = begin(agent)
    decide(agent, client, round_id)
    ended = get_round(client, round_id)
    assert (ended["stage"], ended["kept"]) == ("finished", False)
    assert versions(client) == {1: True, 2: False}


def test_the_improver_stops_after_30_calls_counted_across_its_pauses(
    client, agent, think
):
    model = think(
        *[use(READ) for _ in range(9)],
        change(),
        *[use(READ) for _ in range(40)],
    )
    round_id = begin(agent)
    assert len(model.prompts) == 10
    decide(agent, client, round_id)
    assert len(model.prompts) == improver.CALL_LIMIT == 30
    ended = get_round(client, round_id)
    assert (ended["stage"], ended["kept"]) == ("finished", False)
    assert ended["why"] == "The improver ended without evaluating it."


def test_an_evaluation_the_round_cant_afford_is_refused(client, agent, think):
    model = think(change(), use(EVALUATE), done())
    round_id = begin(agent)
    limit(0.05)
    decide(agent, client, round_id)
    assert "Its evaluations could cost about" in told(model)[-1]
    ended = get_round(client, round_id)
    assert (ended["kept"], len(ended["evaluations"])) == (False, len(SETS))


def test_an_evaluation_is_cut_short_once_the_limit_is_spent(
    client, agent, think, claim_agents
):
    """Its claims cost far more than the last version's did."""
    model = think(change(), use(EVALUATE), done())
    # One claim at a time, so the first one's cost is known before the next starts.
    post(client, "/settings", method="PUT", body=_one_agent(client))
    round_id = begin(agent)
    answer = claim_agents.on_call

    def costly(claim_id):
        fresh = claim_id not in claim_agents.scripts
        answer(claim_id)
        if fresh:
            for reply in claim_agents.scripts[claim_id]:
                priced(reply, 5.0)

    claim_agents.on_call = costly
    decide(agent, client, round_id)
    ended = get_round(client, round_id)
    assert (ended["kept"], versions(client)) == (False, {1: True, 2: False})
    assert "stopped partway" in told(model)[-1]
    assert {run["status"] for run in ended["evaluations"][3:]} == {"stopped"}


def _one_agent(client):
    settings = client.get("/api/settings").json()["current"]
    return {
        name: value
        for name, value in settings.items()
        if name not in ("settings_id", "changed_by", "changed_at")
    } | {"agents": 1}


def test_a_stop_while_the_improver_thinks_ends_its_work(client, agent, think):
    model = think(use(READ), use(READ), done())

    def stop():
        if len(model.prompts) == 1:
            post(client, "/rounds/1/stop")

    model.on_call = stop
    round_id = begin(agent)
    assert len(model.prompts) == 2  # the call that was under way, and none after it
    ended = get_round(client, round_id)
    assert (ended["stage"], ended["stopped_by"]) == ("stopped", "Dana Whitfield")
    # That call is still paid for.
    assert ended["cost"]["improver"] == pytest.approx(0.02)
    assert saved() == []


def test_a_stop_during_an_evaluation_starts_no_more_claims(
    client, agent, think, claim_agents, monkeypatch
):
    model = think(change(), use(EVALUATE), done())
    round_id = begin(agent)
    post(client, "/settings", method="PUT", body=_one_agent(client))
    answer = claim_agents.on_call
    worked = []

    def stop(claim_id):
        answer(claim_id)
        worked.append(claim_id)
        if len(worked) == 1:
            post(client, f"/rounds/{round_id}/stop")

    claim_agents.on_call = stop
    # One claim at a time, so the ones after it are yet to start.
    swarm = dispatcher.swarm
    monkeypatch.setattr(
        improver, "swarm", lambda run, agents, choose: swarm(run, 1, choose)
    )
    calls = len(model.prompts)
    decide(agent, client, round_id)
    assert len(worked) == 1
    assert len(model.prompts) == calls + 1
    ended = get_round(client, round_id)
    assert (ended["stage"], ended["evaluations"][-1]["status"]) == (
        "stopped",
        "stopped",
    )
    assert versions(client) == {1: True, 2: False}
    # The next run can start.
    assert agent.post("/dispatches", json={"agents": 1}).status_code == 202
    finish_runs()
    assert client.get("/api/dispatches/latest").json()["status"] == "finished"


def test_a_round_whose_work_fails_is_stopped_and_says_why(client, agent, think, caplog):
    think()  # the model has nothing to say, so its call raises
    ended = get_round(client, begin(agent))
    assert ended["stage"] == "stopped"
    assert ended["ended_why"]
    assert "Round 1 failed" in caplog.text


def test_a_model_call_that_fails_is_tried_again(client, agent, think):
    model = think(use(READ), done())
    failed = []

    def fail_once():
        if not failed:
            failed.append(True)
            raise TimeoutError("The provider timed out")

    model.on_call = fail_once
    ended = get_round(client, begin(agent))
    assert ended["stage"] == "finished"
    assert ended["cost"]["improver"] == pytest.approx(0.02)


def test_first_evaluations_that_cant_be_afforded_never_reach_the_improver(
    client, agent, think
):
    dispatcher.evaluate(4, "evaluation", tiny=False)  # which gives a cost to go by
    limit(0.01)
    model = think(done())
    ended = get_round(client, begin(agent))
    assert ended["stage"] == "stopped"
    assert ended["ended_why"].startswith("Version 1 needs its first scores.")
    assert model.prompts == []


def test_an_approval_during_a_dispatch_records_nothing(
    client, agent, think, real_lock, monkeypatch
):
    think(*whole_round())
    round_id = begin(agent)
    before = get_round(client, round_id)
    going, over = threading.Event(), threading.Event()

    def dispatch(agents, resuming):
        going.set()
        over.wait(30)

    monkeypatch.setattr(service, "dispatch", dispatch)
    # A dispatch can run while the round waits.
    assert agent.post("/dispatches", json={"agents": 3}).status_code == 202
    assert going.wait(30)
    refused = send(agent, before["proposals"][0]["proposal_id"])
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        "A dispatch is running. Wait for it to finish.",
    )
    assert get_round(client, round_id) == before
    over.set()
    finish_runs()
    decide(agent, client, round_id)
    assert get_round(client, round_id)["stage"] == "recipe_waiting"


def test_a_refusal_names_the_round_thats_being_worked(client, agent, think, real_lock):
    model = think(use(READ), done())
    going, over = threading.Event(), threading.Event()

    def wait():
        going.set()
        over.wait(30)

    model.on_call = wait
    started = agent.post("/rounds", json=DANA)
    assert going.wait(30)
    reason = "The improver is working on round 1. Wait for it to finish."
    evaluation = {"agents": 1, "claim_set": "evaluation", "tiny": True}
    for path, body in (
        ("/rounds", DANA),
        ("/dispatches", {"agents": 3}),
        ("/evaluations", evaluation),
    ):
        refused = agent.post(path, json=body)
        assert (refused.status_code, refused.json()["detail"]) == (409, reason)
    over.set()
    finish_runs()
    assert get_round(client, started.json()["round_id"])["stage"] == "finished"


def test_the_same_approval_sent_twice_counts_once(client, agent, think):
    think(*whole_round())
    round_id = begin(agent)
    [proposal] = get_round(client, round_id)["proposals"]
    decide(agent, client, round_id)
    again = send(agent, proposal["proposal_id"])
    assert (again.status_code, again.json()["detail"]) == (
        409,
        f"Proposal {proposal['proposal_id']} has already been decided",
    )
    assert versions(client) == {1: True, 2: True}


def test_a_waiting_round_survives_a_restart_of_the_service(client, think):
    think(*whole_round())
    with TestClient(service.app) as running:
        finish_runs()
        round_id = begin(running)
    with TestClient(service.app) as running:
        finish_runs()
        assert get_round(client, round_id)["stage"] == "change_waiting"
        decide(running, client, round_id)
    assert get_round(client, round_id)["stage"] == "recipe_waiting"
    assert current(client) == 2


def test_a_round_being_worked_is_stopped_when_the_service_starts(client, think):
    round_id = post(client, "/rounds", DANA | {"thread_id": "t"})["round_id"]
    with TestClient(service.app):
        finish_runs()
    ended = get_round(client, round_id)
    assert ended["stage"] == "stopped"
    assert ended["ended_why"].startswith("The agent's service stopped")


def test_a_round_whose_saved_progress_is_gone_is_stopped(
    client, agent, think, monkeypatch
):
    model = think(change(), done())
    round_id = begin(agent)
    [proposal] = get_round(client, round_id)["proposals"]
    calls = len(model.prompts)
    monkeypatch.setattr(checkpoints, "memory", type(checkpoints.memory)())
    refused = send(agent, proposal["proposal_id"])
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        f"Round {round_id} was stopped. {improver.LOST}",
    )
    ended = get_round(client, round_id)
    assert (ended["stage"], ended["ended_why"]) == ("stopped", improver.LOST)
    assert ended["proposals"] == [proposal]  # the approval isn't recorded
    assert versions(client) == {1: True}
    assert len(model.prompts) == calls
    think(done())
    begin(agent)  # and another round can start


def test_only_a_handler_who_may_change_the_agent_starts_a_round(client, agent, think):
    think(done())
    refused = agent.post("/rounds", json={"handler_id": "HND-02"})
    assert (refused.status_code, refused.json()["detail"]) == (
        403,
        "HND-02 can't change the agent",
    )
    assert client.get("/api/rounds").json() == []
    begin(agent)  # the lock is free again


def test_the_backend_passes_on_what_a_handler_asks_for(
    client, agent, think, monkeypatch
):
    """From the page's operations to the improver and back."""
    think(*whole_round())
    monkeypatch.setattr(
        agent_service, "ask", lambda path, body, _: agent.post(path, json=body)
    )
    assert client.post("/api/rounds/start").status_code == 202
    finish_runs()
    [proposal] = get_round(client, 1)["proposals"]
    path = f"/api/proposals/{proposal['proposal_id']}/decide"
    rejection = {"approved": False, "reason": "Too long"}
    assert client.post(path, json=rejection).status_code == 202
    finish_runs()
    [decided, *_] = get_round(client, 1)["proposals"]
    assert (decided["decided_by"], decided["rejection"]) == (
        "Dana Whitfield",
        "Too long",
    )
    assert client.post(path, json=rejection).status_code == 409
    assert client.post("/api/proposals/99/decide", json=rejection).status_code == 404


def test_the_improvers_work_is_one_session_and_its_claims_have_the_rounds_tag(
    client, agent, think, monkeypatch
):
    recorder = Recorder()
    monkeypatch.setattr(tracing, "handlers", lambda: [recorder])
    think(*whole_round())
    round_id = begin(agent)
    thread_id = get_round(client, round_id)["thread_id"]
    decide(agent, client, round_id)
    decide(agent, client, round_id)
    traces = list(zip(recorder.sessions, recorder.tags, strict=True))
    own = [tags for session, tags in traces if session == f"round-1-{thread_id}"]
    assert own == [["round-1"]] * 3  # from its start, and after each decision
    claims = [tags for session, tags in traces if session.startswith("CLM-")]
    assert len(claims) == 24
    assert {tuple(tags) for tags in claims} == {
        (f"evaluation-{run}", "round-1") for run in range(1, 7)
    }
    assert len(traces) == 27
