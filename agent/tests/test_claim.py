"""The claim agent looks up what it needs, and work_claim handles its failures."""

import httpx
import pytest
from langchain_core.messages import AIMessage

from agent import graph, main, tools
from agent.tests.test_agent import StubModel, call
from agent.tools import BackendError, call_backend, tools_for


class FlakyModel(StubModel):
    """A stub model whose model calls with these numbers fail."""

    failing: list[int] = []
    calls: int = 0

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        if self.calls in self.failing:
            raise TimeoutError("The provider timed out")
        return super()._generate(messages, stop, run_manager, **kwargs)


@pytest.fixture(autouse=True)
def quick_retries(monkeypatch):
    monkeypatch.setattr(graph, "RETRY_DELAY", 0)


def decide(decision, payout):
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


def stub(*messages):
    return StubModel(messages=iter(messages))


def raising(claim_id, thread_id, run=None, llm=None):
    """Start the claim as start does, then fail as a provider outage would."""
    try:
        main.call_backend(
            "POST", f"/api/claims/{claim_id}/start", {"thread_id": thread_id}
        )
    except main.BackendError as error:
        raise main.NotStarted(str(error)) from error
    raise main.BackendError("503: The model is unavailable")


def test_the_agent_looks_up_the_sections_it_needs(client):
    model = stub(
        call("get_claim"),
        call("list_sections"),
        call("read_section", document="manual", number=9),
        call("read_section", document="manual", number=99),
        call(
            "record_decision",
            decision="refer",
            payout=0,
            section="Section 5, Baggage and Personal Effects",
            reason="A third claim in 12 months. Manual section 9.",
        ),
    )
    assert main.work_claim("CLM-1001", model) == "CLM-1001  refer  $0.00"
    steps = client.get("/api/claims/CLM-1001/steps").json()
    reads = [s["content"] for s in steps if s["kind"] == "read"]
    assert len(reads) == 1
    assert reads[0].startswith("Manual section 9: Repeat claims\n\n")
    contents = [s["content"] for s in steps if s["kind"] == "tool_result"]
    assert any(c.startswith('list_sections: [{"document":"wording"') for c in contents)
    assert any(c.startswith("read_section: Refused with status 404") for c in contents)


def test_work_claim_decides_and_pays(client):
    model = stub(*decide("approve", 420.0))
    assert main.work_claim("CLM-1001", model) == "CLM-1001  approve  $420.00  paid"


def test_a_held_approval_waits_for_sign_off(client):
    assert main.work_claim("CLM-1002", stub(*decide("approve", 1350.0))) == (
        "CLM-1002  approve  $1,350.00  waiting for sign-off"
    )
    assert client.get("/api/claims/CLM-1002").json()["payment"] is None


def test_a_failed_claim_goes_back_to_the_queue_then_to_a_handler(client, monkeypatch):
    monkeypatch.setattr(main, "start", raising)
    assert main.work_claim("CLM-1001") == (
        "CLM-1001  failed once, back in the queue: BackendError: 503: The model is"
        " unavailable"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["failures"]) == ("waiting", 1)
    assert main.work_claim("CLM-1001").startswith(
        "CLM-1001  failed twice, left for a handler: BackendError: 503"
    )
    assert client.get("/api/claims/CLM-1001").json()["status"] == "left_for_handler"
    assert main.work_claim("CLM-1001") == (
        "CLM-1001  not started: 409: Claim CLM-1001 is not waiting"
    )
    assert client.get("/api/claims/CLM-1001").json()["failures"] == 2


def test_an_agent_that_ends_without_a_decision_fails(client):
    line = main.work_claim("CLM-1001", stub(call("get_claim"), AIMessage("Hmm.")))
    assert line == (
        "CLM-1001  failed once, back in the queue: The agent ended without a decision"
    )
    assert len(client.get("/api/claims/CLM-1001/steps").json()) == 3


def test_a_looping_agent_fails(client):
    looping = [call("get_policy", policy_id="POL-2001") for _ in range(31)]
    line = main.work_claim("CLM-1001", stub(*looping))
    assert line == (
        "CLM-1001  failed once, back in the queue: TooManyModelCalls: No decision"
        " after 30 model calls"
    )
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


def test_a_failed_model_call_is_tried_again(client):
    model = FlakyModel(messages=iter(decide("refer", 0)), failing=[1, 2])
    assert main.work_claim("CLM-1001", model) == "CLM-1001  refer  $0.00"
    assert model.calls == 4


def test_a_model_that_keeps_failing_fails_the_claim(client):
    model = FlakyModel(messages=iter(decide("refer", 0)), failing=[1, 2, 3])
    assert main.work_claim("CLM-1001", model) == (
        "CLM-1001  failed once, back in the queue: TimeoutError: The provider timed out"
    )


def test_a_failure_after_the_decision_keeps_the_decision(client, monkeypatch, caplog):
    """The step after the payment can't be recorded. The claim is still paid."""
    original = graph.record

    def record(claim_id, found):
        if found[0][1].startswith("Paid"):
            raise main.BackendError("503: The backend is restarting")
        original(claim_id, found)

    monkeypatch.setattr(graph, "record", record)
    model = stub(*decide("approve", 420.0))
    assert main.work_claim("CLM-1001", model) == "CLM-1001  approve  $420.00  paid"
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["failures"]) == ("decided", 0)
    assert "CLM-1001 failed after its decision: BackendError: 503" in caplog.text


def test_a_backend_that_breaks_is_reported_in_its_own_words(monkeypatch):
    """A 500 is plain text, not the JSON of a refusal."""
    broken = httpx.Response(500, text="Internal Server Error")
    monkeypatch.setattr(tools, "request", lambda *_: broken)
    with pytest.raises(BackendError, match="^500: Internal Server Error$"):
        call_backend("GET", "/api/claims")


def test_the_agent_works_out_the_payout_with_the_payout_tool(client):
    lines = [
        {"description": "Hotel, meals and taxis", "amount": 420, "kind": "expense"}
    ]
    model = stub(
        call("calculate_payout", benefit="trip_delay", lines=lines),
        *decide("approve", 420.0),
    )
    assert main.work_claim("CLM-1001", model) == "CLM-1001  approve  $420.00  paid"
    steps = client.get("/api/claims/CLM-1001/steps").json()
    result = next(s["content"] for s in steps if s["kind"] == "tool_result")
    assert result == (
        'calculate_payout: {"calculation":[{"step":"Hotel, meals and taxis",'
        '"amount":420.0}],"payout":420.0,"needs_sign_off":false}'
    )


def test_the_payout_tool_takes_no_claim_or_policy_id():
    [tool] = [t for t in tools_for("CLM-1001") if t.name == "calculate_payout"]
    assert set(tool.args) == {"benefit", "lines", "paid_by_others"}
