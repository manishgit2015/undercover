"""Work that was stopped carries on from its last saved step. Each test stops the
agent as a kill would, with an exception that no error handling catches, then
works the claim again with a new graph on the same saved progress."""

import re
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from psycopg import OperationalError
from psycopg.errors import DeadlockDetected, InvalidSchemaName, UniqueViolation

from agent import checkpoints, graph, main, tools
from agent.tests.test_agent import StubModel, call
from agent.tests.test_claim import decide, stub

LINE = "CLM-1001  approve  $420.00  paid"
AGENT = Path(main.__file__).parent


class Killed(BaseException):
    """The process was killed."""


@pytest.fixture(autouse=True)
def quick_retries(monkeypatch):
    monkeypatch.setattr(graph, "RETRY_DELAY", 0)


class DyingModel(StubModel):
    """A stub model whose process is killed on its model call with this number."""

    dies_on: int
    calls: int = 0

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        if self.calls == self.dies_on:
            raise Killed
        return super()._generate(messages, stop, run_manager, **kwargs)


@pytest.fixture
def kill_after(monkeypatch):
    """Kill the agent just after the backend has done what it asked for on this
    path, before the graph saves that it's done."""

    def arrange(path):
        original = tools.request

        def request(method, url, body=None):
            response = original(method, url, body)
            if method == "POST" and url.endswith(path):
                monkeypatch.setattr(tools, "request", original)
                raise Killed
            return response

        monkeypatch.setattr(tools, "request", request)

    return arrange


def claim(client):
    return client.get("/api/claims/CLM-1001").json()


def steps(client):
    return client.get("/api/claims/CLM-1001/steps").json()


def test_a_claim_stopped_partway_carries_on(client):
    first = DyingModel(messages=iter([call("get_claim")]), dies_on=2)
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", first)
    stopped = claim(client)
    assert (stopped["status"], len(steps(client))) == ("in_progress", 2)

    second = stub(decide("approve", 420.0)[-1])
    assert main.work_claim("CLM-1001", second) == LINE
    done = claim(client)
    assert (done["thread_id"], done["failures"]) == (stopped["thread_id"], 0)
    # The model sees what it did before the stop, and isn't asked for it again.
    assert len(second.prompts) == 1
    assert second.prompts[0][-1].name == "get_claim"
    assert [s["kind"] for s in steps(client)] == [
        *(["tool_call", "tool_result"] * 2),
        "message",
    ]


def test_a_claim_stopped_as_its_decision_was_saved_is_decided_once(client, kill_after):
    kill_after("/decision")
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", stub(*decide("approve", 420.0)))
    decided = claim(client)
    assert (decided["status"], decided["payment"]) == ("decided", None)

    again = stub()
    assert main.work_claim("CLM-1001", again) == LINE
    assert again.prompts == []
    assert claim(client)["decision"] == decided["decision"]


def test_an_approval_stopped_before_its_payment_is_paid_by_the_next_run(
    client, monkeypatch, capsys
):
    original = graph.call_backend

    def die_paying(method, path, body=None):
        if path.endswith("/payment"):
            raise Killed
        return original(method, path, body)

    monkeypatch.setattr(graph, "call_backend", die_paying)
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", stub(*decide("approve", 420.0)))
    monkeypatch.setattr(graph, "call_backend", original)
    assert claim(client)["status"] == "decided"
    leave_waiting(client)

    model = stub()
    summary = main.work_queue(llm=stub(), claim_llm=model)
    assert summary == f"{main.CARRIED_ON}\n{LINE}"
    assert capsys.readouterr().out.startswith(f"{LINE}\n")
    assert model.prompts == []
    assert claim(client)["payment"]["amount"] == 420.0
    run = client.get("/api/runs/latest").json()
    assert (run["status"], run["summary"]) == ("finished", summary)


def test_a_claim_stopped_as_it_was_paid_is_paid_once(client, kill_after):
    kill_after("/payment")
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", stub(*decide("approve", 420.0)))
    paid = claim(client)
    assert paid["payment"]["amount"] == 420.0
    assert client.get("/api/unfinished-claims").json() == []


def test_a_claim_stopped_before_anything_was_saved_starts_again(client, kill_after):
    kill_after("/start")
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", stub())
    stopped = claim(client)
    assert (stopped["status"], steps(client)) == ("in_progress", [])

    assert main.work_claim("CLM-1001", stub(*decide("approve", 420.0))) == LINE
    done = claim(client)
    assert (done["thread_id"], done["failures"]) == (stopped["thread_id"], 0)


def test_a_claim_that_fails_starts_afresh_on_a_new_thread(client):
    main.work_claim("CLM-1001", stub(call("get_claim"), AIMessage("Hmm.")))
    failed = claim(client)
    assert (failed["status"], failed["failures"]) == ("waiting", 1)
    first_thread = steps(client)[0]["thread_id"]

    model = stub(*decide("approve", 420.0))
    assert main.work_claim("CLM-1001", model) == LINE
    assert claim(client)["thread_id"] != first_thread
    assert [m.type for m in model.prompts[0]] == ["system", "human"]


def test_an_agent_that_ended_without_a_decision_before_the_stop_fails(
    client, monkeypatch
):
    original = main.settle

    def die(claim_id, problem):
        raise Killed

    monkeypatch.setattr(main, "settle", die)
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", stub(AIMessage("Hmm.")))
    monkeypatch.setattr(main, "settle", original)
    model = stub()
    assert main.work_claim("CLM-1001", model) == (
        "CLM-1001  failed once, back in the queue: The agent ended without a decision"
    )
    assert model.prompts == []


def test_model_calls_before_a_stop_count_toward_the_limit(client):
    looping = [call("get_policy", policy_id="POL-2001") for _ in range(51)]
    first = DyingModel(messages=iter(looping[:20]), dies_on=21)
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", first)
    second = stub(*looping[20:])
    line = main.work_claim("CLM-1001", second)
    assert "TooManyModelCalls" in line
    assert len(first.prompts) + len(second.prompts) == 30


def leave_waiting(client, *claim_ids):
    """Refer every waiting claim except these, so the queue holds only them."""
    for summary in client.get("/api/claims").json():
        claim_id = summary["claim_id"]
        if summary["status"] == "waiting" and claim_id not in claim_ids:
            client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "x"})
            body = {"decision": "refer", "payout": 0, "section": "S", "reason": "R."}
            client.post(f"/api/claims/{claim_id}/decision", json=body)


def test_a_claim_carried_on_takes_no_place_under_the_cap(client, capsys):
    dying = DyingModel(messages=iter([call("get_claim")]), dies_on=2)
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", dying)
    leave_waiting(client, "CLM-1003", "CLM-1004")
    queue = stub(
        call("work_claim", claim_id="CLM-1003"),
        call("work_claim", claim_id="CLM-1004"),
        AIMessage("Worked 1 claim."),
    )
    claims = stub(decide("approve", 420.0)[-1], *decide("refer", 0))
    main.work_queue(1, queue, claims)

    assert capsys.readouterr().out.splitlines() == [
        LINE,
        "CLM-1003  refer  $0.00",
        "Worked 1 claim.",
    ]
    assert queue.prompts[0][-1].content == (
        "Run 1. Work the waiting claims, at most 1 new claims.\n\n"
        f"{main.CARRIED_ON}\n{LINE}"
    )
    assert queue.prompts[-1][-1].text.endswith("cap of 1 claims is reached")


def test_a_claim_that_fails_when_carried_on_is_tried_again_in_the_run(client):
    dying = DyingModel(messages=iter([call("get_claim")]), dies_on=2)
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", dying)
    leave_waiting(client)
    queue = stub(call("work_claim", claim_id="CLM-1001"), AIMessage("Done."))
    main.work_queue(1, queue, stub(AIMessage("Hmm."), *decide("approve", 420.0)))
    done = claim(client)
    assert (done["failures"], done["payment"]["amount"]) == (1, 420.0)


def test_progress_is_saved_on_supabase_when_its_address_is_set(monkeypatch):
    opened = []
    monkeypatch.setattr(checkpoints, "on_supabase", opened.append)
    assert checkpoints.checkpointer() is checkpoints.memory
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret@127.0.0.1:9/postgres")
    checkpoints.checkpointer()
    assert opened == ["postgresql://user:secret@127.0.0.1:9/postgres"]


def test_supabase_gets_a_small_pool_over_tls_in_our_schema(monkeypatch):
    seen = {}

    class Pool:
        def __init__(self, url, **options):
            seen.update(options)

        def close(self):
            """Nothing was opened."""

    class Saver:
        def __init__(self, pool):
            seen["pool"] = pool

        def setup(self):
            seen["set_up"] = True

    monkeypatch.setattr(checkpoints, "ConnectionPool", Pool)
    monkeypatch.setattr(checkpoints, "PostgresSaver", Saver)
    saver = checkpoints.on_supabase.__wrapped__("postgresql://127.0.0.1:9/postgres")
    assert isinstance(saver, Saver)
    assert seen["set_up"]
    assert seen["max_size"] == 2
    assert seen["kwargs"]["options"] == "-c search_path=undercover"
    assert seen["kwargs"]["sslmode"] == "require"
    assert seen["kwargs"]["autocommit"]


@pytest.fixture
def saver(monkeypatch):
    """A saver whose set-up fails this many times, then works, and its pool."""

    def arrange(failures, error):
        calls = []

        class Pool:
            def __init__(self, url, **options):
                """Nothing is opened."""

            def close(self):
                calls.append("closed")

        class Saver:
            def __init__(self, pool):
                """Nothing is opened."""

            def setup(self):
                calls.append("set up")
                if calls.count("set up") <= failures:
                    raise error

        monkeypatch.setattr(checkpoints, "ConnectionPool", Pool)
        monkeypatch.setattr(checkpoints, "PostgresSaver", Saver)
        monkeypatch.setattr(checkpoints, "SETUP_SECONDS", 0)
        return calls

    return arrange


@pytest.mark.parametrize("error", [UniqueViolation(), DeadlockDetected()])
def test_two_processes_that_set_up_at_once_both_succeed(saver, error):
    calls = saver(2, error)
    checkpoints.on_supabase.__wrapped__("postgresql://127.0.0.1:9/postgres")
    assert calls == ["set up"] * 3


@pytest.mark.parametrize(
    ("error", "tries"), [(InvalidSchemaName(), 5), (OperationalError(), 1)]
)
def test_a_set_up_that_fails_closes_its_connections(saver, error, tries):
    calls = saver(99, error)
    with pytest.raises(type(error)):
        checkpoints.on_supabase.__wrapped__("postgresql://127.0.0.1:9/postgres")
    assert calls == [*["set up"] * tries, "closed"]


def test_the_agent_has_no_sql_of_its_own():
    sql = re.compile(r"\b(SELECT|INSERT INTO|UPDATE \w+ SET|DELETE FROM|sqlalchemy)\b")
    for path in AGENT.glob("*.py"):
        assert not sql.search(path.read_text(encoding="utf-8")), path.name
