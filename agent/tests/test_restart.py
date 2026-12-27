"""Work that was stopped carries on from its last saved step. Each test stops the
agent as a kill would, with an exception that no error handling catches, then
works the claim again with a new graph on the same saved progress."""

import re
from functools import cache
from itertools import count
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import OperationalError
from psycopg.errors import DeadlockDetected, InvalidSchemaName, UniqueViolation
from psycopg_pool import ConnectionPool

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


@pytest.mark.parametrize("save", [1, 2, 3, 4, 5, 6, 7])
def test_a_claim_stopped_between_a_nodes_result_and_its_checkpoint_carries_on(
    client, monkeypatch, save
):
    """LangGraph saves what a node returned, then the step after it. A kill between
    the two leaves work to do that it doesn't list as next."""
    original = checkpoints.memory.put
    saves = count(1)

    def put(*args):
        if next(saves) == save:
            raise Killed
        return original(*args)

    model = stub(call("get_claim"), *decide("approve", 420.0))
    monkeypatch.setattr(checkpoints.memory, "put", put)
    with pytest.raises(Killed):
        main.work_claim("CLM-1001", model)
    stopped = claim(client)

    assert main.work_claim("CLM-1001", model) == LINE
    done = claim(client)
    assert (done["thread_id"], done["failures"]) == (stopped["thread_id"], 0)
    assert len(model.prompts) == 3  # no model call is repeated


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
    client, monkeypatch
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

    model = stub()
    assert main.work_claim("CLM-1001", model) == LINE
    assert model.prompts == []
    assert claim(client)["payment"]["amount"] == 420.0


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


def test_progress_is_saved_on_supabase_when_its_address_is_set(monkeypatch):
    opened = []

    @cache
    def on_supabase(url):
        opened.append(url)
        return ConnectionPool(url, open=False)

    monkeypatch.setattr(checkpoints, "on_supabase", on_supabase)
    assert checkpoints.checkpointer() is checkpoints.memory
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret@127.0.0.1:9/postgres")
    first, second = checkpoints.checkpointer(), checkpoints.checkpointer()
    # Each piece of work gets a saver, with a lock of its own, on the same pool.
    assert isinstance(first, PostgresSaver)
    assert isinstance(second, PostgresSaver)
    assert first.lock is not second.lock
    assert first.conn is second.conn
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
    pool = checkpoints.on_supabase.__wrapped__("postgresql://127.0.0.1:9/postgres")
    assert isinstance(pool, Pool)
    assert seen["set_up"]
    assert seen["max_size"] == 4
    assert seen["timeout"] == 120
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
