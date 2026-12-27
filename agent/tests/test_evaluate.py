"""An evaluation: the dispatcher and the claim agent, on copies of claims that end
with it. The model is a stub, with a script for each claim."""

import httpx
import pytest
from langchain_core.exceptions import ModelRateLimitError
from sqlalchemy import select

from agent import checkpoints, dispatcher, main, service, tools
from agent.tests.swarm import decide, give_up
from agent.tests.test_dispatch import busy, claim, model, quick_retries
from backend.database import engine
from backend.evaluations import labels
from backend.seed import seed

__all__ = ["model", "quick_retries"]


def evaluations(client):
    return client.get("/api/evaluations").json()


def saved_threads():
    """The threads that have saved progress."""
    return {item.config.get("configurable", {})["thread_id"] for item in progress()}


def progress():
    return list(checkpoints.memory.list(None))


def test_an_evaluation_works_its_copies_and_leaves_the_queue(client, model, capsys):
    before = client.get("/api/claims").json()
    dispatcher.evaluate(25, "evaluation", tiny=False)
    [run] = evaluations(client)
    assert (run["status"], run["agents"], run["tiny"]) == ("finished", 25, False)
    assert (run["model"], run["reasoning_effort"]) == ("openai/gpt-6-luna", "low")
    assert run["measures"]["straight_through"] == 0
    assert len(capsys.readouterr().out.splitlines()) == 25
    assert {c for c, _ in model.prompts} == {f"{c['claim_id']}-1" for c in before}
    assert client.get("/api/claims").json() == before

    dispatcher.dispatch(25)
    latest = client.get("/api/dispatches/latest").json()
    assert {c["claim_id"] for c in latest["claims"]} == {c["claim_id"] for c in before}


def test_a_copys_progress_is_gone_when_it_ends(client, model):
    """A held copy, one that fails twice and three that are decided."""
    model.scripts = {}
    ids = tiny_ids(client)
    held, failed = (f"{claim_id}-2" for claim_id in ids[:2])
    model.scripts[held] = decide("approve", 1350.0)
    model.scripts[failed] = give_up() + give_up()
    dispatcher.evaluate(2, "evaluation", tiny=True)
    assert claim(client, held)["status"] == "waiting_for_sign_off"
    assert claim(client, failed)["status"] == "left_for_handler"
    assert progress() == []
    assert evaluations(client)[0]["status"] == "finished"


def tiny_ids(client):
    """The tiny claims, from an evaluation that nobody works."""
    body = {"agents": 1, "model": "m", "reasoning_effort": "low"}
    body |= {"claim_set": "evaluation", "tiny": True}
    created = client.post("/api/evaluations", json=body).json()
    return [claim_id.rpartition("-")[0] for claim_id in created["claim_ids"]]


def test_a_dispatchs_held_claim_keeps_its_progress(client, model):
    model.scripts["CLM-1002"] = decide("approve", 1350.0)
    main.work_claim("CLM-1002")
    dispatcher.evaluate(3, "evaluation", tiny=True)
    assert saved_threads() == {claim(client, "CLM-1002")["thread_id"]}


def test_a_copy_that_stays_busy_counts_as_a_referral(client, model):
    slow = f"{tiny_ids(client)[0]}-2"
    model.scripts[slow] = [decide()[0], *busy() * dispatcher.TRIES]
    dispatcher.evaluate(5, "evaluation", tiny=True)
    run = evaluations(client)[0]
    assert run["status"] == "finished"
    assert run["measures"]["straight_through"] == 0
    left = claim(client, slow)
    assert (left["status"], left["decision"]) == ("in_progress", None)
    assert progress() == []
    # Nobody carries it on.
    assert client.get("/api/unfinished-claims").json() == []


def test_an_evaluation_ends_when_a_copys_progress_cant_be_cleared(
    client, model, monkeypatch, caplog
):
    slow = f"{tiny_ids(client)[0]}-2"
    model.scripts[slow] = busy() * dispatcher.TRIES
    original = main.get_claim
    calls = []

    def get_claim(claim_id):
        calls.append(claim_id)
        if calls.count(slow) > dispatcher.TRIES:
            raise httpx.ConnectError("Connection refused")
        return original(claim_id)

    monkeypatch.setattr(main, "get_claim", get_claim)
    dispatcher.evaluate(1, "evaluation", tiny=True)
    assert evaluations(client)[0]["status"] == "finished"
    assert f"{slow} still has saved progress" in caplog.text


def test_the_command_doesnt_work_a_copy(client, model):
    copy = f"{tiny_ids(client)[0]}-1"
    line = main.work_claim(copy)
    assert line == f"{copy}  not started: it's an evaluation's copy"
    assert claim(client, copy)["status"] == "waiting"
    assert model.prompts == []


def test_no_prompt_holds_anything_from_the_labels(client, model):
    """The payouts are made up, so they can't be in a prompt by chance."""
    with engine().begin() as db:
        for number, claim_id in enumerate(db.execute(select(labels.c.claim_id)).all()):
            db.execute(
                labels.update()
                .where(labels.c.claim_id == claim_id[0])
                .values(payout=7_000_000 + number)
            )
    dispatcher.evaluate(25, "held_out", tiny=False)
    texts = "\n".join(str(m.content) for _, prompt in model.prompts for m in prompt)
    assert len(model.prompts) == 50
    assert "70000" not in texts
    for word in ("handler_decision", "handler_payout", "held_out", "tiny"):
        assert word not in texts


def test_a_reseed_during_an_evaluation_gives_no_500(client, model, monkeypatch):
    statuses = []
    original = tools.request

    def request(method, path, body=None):
        response = original(method, path, body)
        statuses.append(response.status_code)
        return response

    def reseed(claim_id):
        model.on_call = lambda claim_id: None
        seed(engine())

    monkeypatch.setattr(tools, "request", request)
    model.on_call = reseed
    with pytest.raises(main.BackendError, match="404: Run 1 not found"):
        dispatcher.evaluate(1, "evaluation", tiny=True)
    assert 404 in statuses
    assert max(statuses) < 500
    assert evaluations(client) == []


def test_the_service_starts_an_evaluation(monkeypatch):
    asked = []
    monkeypatch.setattr(service, "evaluate", lambda *args: asked.append(args))
    request = service.EvaluationRequest(agents=5, claim_set="held_out", tiny=True)
    assert service.run_evaluation(request) == request
    service.runner.submit(lambda: None).result(timeout=30)
    assert asked == [(5, "held_out", True)]


def test_a_rate_limit_carries_a_copy_on_as_the_same_attempt(client, model):
    slow = f"{tiny_ids(client)[0]}-2"
    first, second = decide("decline")
    model.scripts[slow] = [first, *[ModelRateLimitError("Busy")] * 3, second]
    dispatcher.evaluate(5, "evaluation", tiny=True)
    done = claim(client, slow)
    assert (done["failures"], done["decision"]["decision"]) == (0, "decline")
    assert progress() == []
