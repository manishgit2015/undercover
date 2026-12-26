"""A run of the queue: the queue agent, its to-do list, the cap, retries and
the check for missed claims. Each test scripts both agents with stub models."""

import sqlite3
from contextlib import closing

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent import graph, main, tools
from agent.tests.test_agent import StubModel, call
from agent.tests.test_claim import FlakyModel


@pytest.fixture(autouse=True)
def quick_retries(monkeypatch):
    monkeypatch.setattr(graph, "RETRY_DELAY", 0)


@pytest.fixture
def waiting(database):
    """Leave only the claims named waiting in the queue."""

    def leave(*claim_ids):
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE claims SET status = 'decided'")
            db.executemany(
                "UPDATE claims SET status = 'waiting' WHERE claim_id = ?",
                [(claim_id,) for claim_id in claim_ids],
            )

    return leave


def decide(decision: str = "refer", payout: float = 0):
    """A claim agent's script that decides its claim."""
    return [
        call("get_claim"),
        call(
            "record_decision",
            decision=decision,
            payout=payout,
            section="Section 3, Trip Delay",
            reason="Covered.",
        ),
    ]


def give_up():
    """A claim agent's script that ends without a decision."""
    return [call("get_claim"), AIMessage(content="Hmm.")]


def todos(*items):
    return call(
        "write_todos",
        todos=[{"content": content, "status": status} for content, status in items],
    )


def work(claim_id):
    return call("work_claim", claim_id=claim_id)


def stub(*messages):
    return StubModel(messages=iter(messages))


def results(model, name="work_claim"):
    """The tool results a queue agent was given, in order."""
    seen = {}
    for prompt in model.prompts:
        for message in prompt:
            if isinstance(message, ToolMessage) and message.name == name:
                seen[id(message)] = message.text
    return list(dict.fromkeys(seen.values()))


def claim(client, claim_id):
    return client.get(f"/api/claims/{claim_id}").json()


def test_a_run_works_the_queue_and_keeps_its_list(client, waiting, capsys):
    waiting("CLM-1001", "CLM-1003")
    queue = stub(
        call("list_claims"),
        todos(
            ("Work CLM-1001", "to_do"),
            ("Work CLM-1003", "to_do"),
            ("Check for missed claims", "to_do"),
        ),
        work("CLM-1001"),
        work("CLM-1003"),
        todos(
            ("Work CLM-1001", "done"),
            ("Work CLM-1003", "done"),
            ("Check for missed claims", "done"),
        ),
        AIMessage(content="Worked 2 claims: 1 approved and paid, 1 referred."),
    )
    claims = stub(*decide("approve", 420.0), *decide())
    summary = main.work_queue(llm=queue, claim_llm=claims)

    assert summary == "Worked 2 claims: 1 approved and paid, 1 referred."
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001  approve  $420.00  paid",
        "CLM-1003  refer  $0.00",
        summary,
    ]
    run = client.get("/api/runs/latest").json()
    assert (run["status"], run["cap"], run["summary"]) == ("finished", 2, summary)
    assert run["model"] == main.model_name()
    assert run["todos"] == [
        {"content": "Work CLM-1001", "status": "done"},
        {"content": "Work CLM-1003", "status": "done"},
        {"content": "Check for missed claims", "status": "done"},
    ]
    assert results(queue, "write_todos") == ["The to-do list has 3 items."]
    instructions = client.get("/api/instructions").json()["queue"]
    system, user = queue.prompts[0][:2]
    assert system.content == instructions
    assert user.content == "Run 1. Work the waiting claims, at most 2 new claims."
    listed = results(queue, "list_claims")[0]
    assert '"claim_id":"CLM-1001"' in listed


def test_the_cap(client, waiting):
    waiting("CLM-1001", "CLM-1003", "CLM-1004", "CLM-1005")
    queue = stub(
        work("CLM-1001"), work("CLM-1003"), work("CLM-1004"), AIMessage("Done.")
    )
    main.work_queue(2, queue, stub(*decide(), *decide()))

    assert results(queue)[-1] == (
        "CLM-1004  not started: The run's cap of 2 claims is reached"
    )
    statuses = [
        claim(client, c)["status"]
        for c in ("CLM-1001", "CLM-1003", "CLM-1004", "CLM-1005")
    ]
    assert statuses == ["decided", "decided", "waiting", "waiting"]


def test_a_failed_claim_doesnt_stop_the_run(client, waiting):
    waiting("CLM-1001", "CLM-1003")
    queue = stub(
        work("CLM-1001"), work("CLM-1003"), work("CLM-1001"), AIMessage("Done.")
    )
    claims = FlakyModel(messages=iter(decide() + decide()), failing=[1, 2, 3])
    main.work_queue(llm=queue, claim_llm=claims)

    assert results(queue) == [
        "CLM-1001  failed once, back in the queue: TimeoutError: The provider"
        " timed out",
        "CLM-1003  refer  $0.00",
        "CLM-1001  refer  $0.00",
    ]
    first = claim(client, "CLM-1001")
    assert (first["status"], first["failures"]) == ("decided", 1)
    assert client.get("/api/runs/latest").json()["status"] == "finished"


def test_a_claim_that_cant_be_settled_doesnt_stop_the_run(
    client, waiting, database, capsys
):
    """An approval of $0.00, which can't be paid or decided again, from before the
    backend refused one. Every run finds it unfinished, and goes on."""
    waiting("CLM-1001", "CLM-1003", "CLM-1004")
    main.work_claim("CLM-1001", stub(*decide("approve", 420.0)))
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("DELETE FROM payments")
        db.execute("UPDATE decisions SET payout = 0")
    for claim_id in ("CLM-1003", "CLM-1004"):
        queue = stub(work(claim_id), AIMessage("Done."), AIMessage("Done."))
        main.work_queue(1, queue, stub(*decide()))
        lines = capsys.readouterr().out.splitlines()
        assert lines[0].startswith("CLM-1001  not confirmed: BackendError: 422")
        assert lines[0].endswith(main.IF_UNFINISHED)
        assert lines[1:3] == [f"{claim_id}  refer  $0.00", "Done."]


def test_a_claim_changed_behind_the_run_doesnt_stop_it(client, waiting):
    """Someone returns a claim to the queue while the run is working it."""
    waiting("CLM-1001", "CLM-1003")
    queue = stub(work("CLM-1001"), work("CLM-1003"), AIMessage("Done."))

    class Interrupted(StubModel):
        def _generate(self, *args, **kwargs):
            client.post("/api/claims/CLM-1001/return")
            return super()._generate(*args, **kwargs)

    claims = Interrupted(messages=iter([AIMessage("Hmm."), *decide()]))
    main.work_queue(2, queue, claims)
    assert results(queue) == [
        "CLM-1001  not confirmed: BackendError: 409: Claim CLM-1001 is not in"
        f" progress, or has been decided. {main.IF_UNFINISHED}",
        "CLM-1003  refer  $0.00",
    ]


@pytest.mark.parametrize(
    ("counted", "recorded"),
    [(False, ("in_progress", 1)), (True, ("left_for_handler", 2))],
)
def test_a_slow_reply_as_a_claim_is_settled_doesnt_stop_the_run(
    client, waiting, monkeypatch, counted, recorded
):
    """The claim's second failure gets no answer in time, whether or not the backend
    counted it, so its line promises nothing about where the claim went."""
    waiting("CLM-1001", "CLM-1003")
    main.work_claim("CLM-1001", stub(*give_up()))
    original = tools.request

    def request(method, path, body=None):
        if path.endswith("/fail"):
            monkeypatch.setattr(tools, "request", original)
            if counted:
                original(method, path, body)
            raise httpx.ReadTimeout("timed out")
        return original(method, path, body)

    monkeypatch.setattr(tools, "request", request)
    queue = stub(work("CLM-1001"), work("CLM-1003"), AIMessage("Done."))
    main.work_queue(2, queue, stub(*give_up(), *decide()))
    assert results(queue) == [
        "CLM-1001  not confirmed: ReadTimeout: timed out. If it isn't finished, the"
        " next run tries again.",
        "CLM-1003  refer  $0.00",
    ]
    after = claim(client, "CLM-1001")
    assert (after["status"], after["failures"]) == recorded


def test_a_retry_takes_no_new_place(client, waiting):
    waiting("CLM-1001", "CLM-1003")
    queue = stub(
        work("CLM-1001"), work("CLM-1001"), work("CLM-1003"), AIMessage("Done.")
    )
    main.work_queue(1, queue, stub(*give_up(), *decide()))

    assert results(queue) == [
        "CLM-1001  failed once, back in the queue: The agent ended without a decision",
        "CLM-1001  refer  $0.00",
        "CLM-1003  not started: The run's cap of 1 claims is reached",
    ]
    assert claim(client, "CLM-1003")["status"] == "waiting"


def test_a_claim_that_fails_twice_is_left_for_a_handler(client, waiting):
    waiting("CLM-1001")
    queue = stub(
        work("CLM-1001"), work("CLM-1001"), work("CLM-1001"), AIMessage("Done.")
    )
    main.work_queue(llm=queue, claim_llm=stub(*give_up(), *give_up()))

    assert results(queue)[1:] == [
        "CLM-1001  failed twice, left for a handler: The agent ended without a"
        " decision",
        "CLM-1001  not started: 409: Claim CLM-1001 is not waiting",
    ]
    left = claim(client, "CLM-1001")
    assert (left["status"], left["failures"]) == ("left_for_handler", 2)


def test_a_missed_claim_is_pointed_out(client, waiting, capsys):
    waiting("CLM-1001", "CLM-1003")
    queue = stub(
        work("CLM-1001"),
        AIMessage("Done."),
        work("CLM-1003"),
        AIMessage("Worked both."),
    )
    summary = main.work_queue(llm=queue, claim_llm=stub(*decide(), *decide()))

    assert summary == "Worked both."
    reminder = queue.prompts[2][-1]
    assert isinstance(reminder, HumanMessage)
    assert reminder.content == (
        "These claims are still waiting and this run should work them: CLM-1003."
        " Work them before you finish."
    )
    assert claim(client, "CLM-1003")["status"] == "decided"


def test_a_claim_still_missed_after_two_reminders_is_named(client, waiting, capsys):
    waiting("CLM-1001", "CLM-1003")
    queue = stub(
        work("CLM-1001"), AIMessage("Done."), AIMessage("Done."), AIMessage("Done.")
    )
    summary = main.work_queue(llm=queue, claim_llm=stub(*decide()))

    note = "Missed: CLM-1003 still waiting when the run finished."
    assert summary == f"Done.\n\n{note}"
    reminders = [m for m in queue.prompts[-1] if isinstance(m, HumanMessage)]
    assert len(reminders) == 3
    assert note in capsys.readouterr().out
    assert client.get("/api/runs/latest").json()["summary"] == summary


def test_a_looping_queue_agent_is_stopped(client, waiting, capsys):
    waiting("CLM-1001")
    limit = main.QUEUE_CALLS + main.CALLS_PER_PLACE
    queue = stub(*(call("list_claims") for _ in range(limit + 5)))
    summary = main.work_queue(1, queue, stub())

    assert summary.startswith("The run stopped: ModelCallLimitExceededError")
    assert len(queue.prompts) == limit == 25
    run = client.get("/api/runs/latest").json()
    assert (run["status"], run["summary"]) == ("finished", summary)
    assert capsys.readouterr().out.strip() == summary


def test_nothing_waiting_starts_no_run(client, waiting, capsys):
    waiting()
    assert main.work_queue(llm=stub(), claim_llm=stub()) == "No claims are waiting."
    assert capsys.readouterr().out == "No claims are waiting.\n"
    assert client.get("/api/runs/latest").status_code == 404
