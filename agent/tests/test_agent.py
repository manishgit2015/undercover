import errno
import io
import socket
import sys
import threading
import time

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage

from agent import __main__ as cli
from agent import graph, main
from agent import lock as run_lock
from agent.tools import tools_for


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies and keeps the prompts it was sent."""

    prompts: list[list[BaseMessage]] = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.prompts.append(messages)
        return super()._generate(messages, stop, run_manager, **kwargs)


def call(name, text="", **args):
    return AIMessage(
        content=text, tool_calls=[{"name": name, "args": args, "id": f"call-{name}"}]
    )


def script(claim_id, policy_id, customer_id, decision, payout, *extra):
    return StubModel(
        messages=iter(
            [
                call("get_claim"),
                call("get_policy", policy_id=policy_id),
                call("get_claim_history", customer_id=customer_id),
                call(
                    "record_decision",
                    decision=decision,
                    payout=payout,
                    section="Section 3, Trip Delay",
                    reason="The delay was covered.",
                ),
                *extra,
            ]
        )
    )


def test_tools_are_named_after_backend_operations(client):
    operations = {
        operation["operationId"]
        for path in client.get("/openapi.json").json()["paths"].values()
        for operation in path.values()
    }
    names = [t.name for t in tools_for("CLM-1001")]
    assert names == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "list_sections",
        "read_section",
        "calculate_payout",
        "record_decision",
    ]
    assert set(names) <= operations


def current(client):
    """The version of the configuration in use."""
    return client.get("/api/configurations/current").json()


def test_what_the_claim_agent_is_built_from_holds_no_score(client):
    version = current(client)
    assert set(version) == {"version", "instructions", "model", "reasoning_effort"}
    assert version["instructions"].startswith("# UnderCover Agent: working a claim")
    assert "read_section" in version["instructions"]


def test_run_approves_and_pays_within_the_limit(client):
    stub = script("CLM-1001", "POL-2001", "CUS-3001", "approve", 420.0)
    main.start("CLM-1001", "thread-1", llm=stub)

    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["thread_id"] == "thread-1"
    assert claim["decision"]["payout"] == 420.0
    assert claim["payment"]["amount"] == 420.0

    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [s["kind"] for s in steps] == [
        *(["tool_call", "tool_result"] * 4),
        "message",
    ]
    assert steps[0]["content"] == "get_claim()"
    assert steps[1]["content"].startswith('get_claim: {"claim_id":"CLM-1001"')
    assert steps[-1]["content"] == "Paid $420.00."
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    assert len(stub.prompts) == 4


def test_run_uses_the_instructions_from_the_backend(client):
    stub = script("CLM-1003", "POL-2003", "CUS-3003", "refer", 0)
    main.start("CLM-1003", "thread-1", llm=stub)
    system = stub.prompts[0][0]
    assert isinstance(system, SystemMessage)
    assert system.content == current(client)["instructions"]


def test_an_approval_over_the_limit_waits_unpaid(client):
    stub = script("CLM-1002", "POL-2002", "CUS-3002", "approve", 1350.0)
    main.start("CLM-1002", "thread-2", llm=stub)

    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["payment"] is None
    steps = client.get("/api/claims/CLM-1002/steps").json()
    assert steps[-1]["content"].startswith("record_decision: ")


def test_the_model_sees_only_its_instructions_and_its_tools(client):
    stub = script(*FIRST_CLAIM, "approve", 420.0)
    main.start("CLM-1001", "thread-1", llm=stub)
    instructions = current(client)["instructions"]
    tools = {t.name for t in tools_for("CLM-1001")}
    for prompt in stub.prompts:
        system, user, *rest = prompt
        assert isinstance(system, SystemMessage)
        assert system.content == instructions
        assert user.type == "human"
        assert user.content == "Claim CLM-1001"
        for message in rest:
            assert isinstance(message, AIMessage | ToolMessage)
            if isinstance(message, ToolMessage):
                assert message.name in tools


def test_the_api_key_never_leaves_the_agent(client, monkeypatch, capsys):
    key = "sk-or-sentinel-0123456789"
    monkeypatch.setenv("OPENROUTER_API_KEY", key)
    assert key not in repr(main.model("openai/gpt-6-luna", "low"))
    print(main.work_claim("CLM-1001", script(*FIRST_CLAIM, "decline", 0)))
    seen = [
        capsys.readouterr().out,
        client.get("/api/claims").text,
        client.get("/api/claims/CLM-1001").text,
        client.get("/api/claims/CLM-1001/steps").text,
    ]
    assert not [text for text in seen if key in text]


FIRST_CLAIM = ("CLM-1001", "POL-2001", "CUS-3001")


def test_a_looping_model_is_stopped(client):
    looping = StubModel(
        messages=iter(
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "get_policy",
                        "args": {"policy_id": "POL-2001"},
                        "id": f"c{n}",
                    }
                ],
            )
            for n in range(graph.MODEL_CALL_LIMIT + 10)
        )
    )
    with pytest.raises(graph.TooManyModelCalls):
        main.start("CLM-1001", "thread-1", llm=looping)
    assert len(looping.prompts) == graph.MODEL_CALL_LIMIT == 30
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"


def test_the_agent_cant_decide_or_pay_another_claim(client):
    client.post("/api/claims/CLM-1002/start", json={"thread_id": "other"})
    client.post(
        "/api/claims/CLM-1002/decision",
        json={"decision": "approve", "payout": 420.0, "section": "S", "reason": "R."},
    )
    stub = StubModel(
        messages=iter(
            [
                call(
                    "record_decision",
                    claim_id="CLM-1002",
                    decision="decline",
                    payout=0,
                    section="Section 9",
                    reason="Excluded.",
                ),
            ]
        )
    )
    main.start("CLM-1001", "thread-1", llm=stub)
    other = client.get("/api/claims/CLM-1002").json()
    assert other["decision"]["decision"] == "approve"
    assert other["payment"] is None
    assert client.get("/api/claims/CLM-1001").json()["decision"]["decision"] == (
        "decline"
    )


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_run_declines_and_refers(client, decision):
    model = script("CLM-1003", "POL-2003", "CUS-3003", decision, 0)
    main.start("CLM-1003", "thread-3", llm=model)
    claim = client.get("/api/claims/CLM-1003").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == decision
    assert claim["payment"] is None


def test_run_needs_a_waiting_claim():
    model = script("CLM-1003", "POL-2003", "CUS-3003", "refer", 0)
    main.start("CLM-1003", "thread-3", llm=model)
    with pytest.raises(main.BackendError, match="409: Claim CLM-1003 is not waiting"):
        main.start("CLM-1003", "thread-4", llm=StubModel(messages=iter([])))


def test_the_model_has_no_way_to_pay(client):
    """Only the graph pays, and only what the backend's record says."""
    stub = StubModel(
        messages=iter(
            [
                call("pay_claim", amount=9000.0),
                *script(*FIRST_CLAIM, "decline", 0).messages,
            ]
        )
    )
    main.start("CLM-1001", "thread-1", llm=stub)
    assert "pay_claim is not a valid tool" in stub.prompts[1][-1].text
    assert client.get("/api/claims/CLM-1001").json()["payment"] is None
    assert "pay_claim" not in current(client)["instructions"]


def test_bad_arguments_go_back_to_the_model(client):
    bad = call("read_section", document="handbook", number="one")
    stub = StubModel(messages=iter([bad, *script(*FIRST_CLAIM, "refer", 0).messages]))
    main.start("CLM-1001", "thread-1", llm=stub)
    assert "Error invoking tool 'read_section'" in stub.prompts[1][-1].text
    assert client.get("/api/claims/CLM-1001").json()["status"] == "decided"


def test_ctrl_c_stops_the_command_at_once(monkeypatch, capsys):
    """The work is in a model call that would take 30 seconds to return."""
    done = threading.Event()
    exits = []

    def interrupt(futures, timeout):
        raise KeyboardInterrupt

    def leave(code):
        exits.append(code)
        done.set()

    monkeypatch.setattr(cli, "wait", interrupt)
    monkeypatch.setattr(cli.os, "_exit", leave)
    started = time.monotonic()
    cli.stoppable(lambda: done.wait(30))
    assert time.monotonic() - started < 2
    assert exits == [130]
    assert capsys.readouterr().err == f"{cli.STOPPED}\n"


def test_a_second_command_is_refused_while_one_runs(monkeypatch, capsys):
    """It would carry on with the claim the first is working, and could fail it."""
    worked = []
    monkeypatch.setattr(cli, "work_claim", worked.append)
    with socket.socket() as first:
        first.bind(("127.0.0.1", 0))
        monkeypatch.setattr(run_lock, "LOCK_PORT", first.getsockname()[1])
        with pytest.raises(SystemExit) as stopped:
            cli.main(["CLM-1001"])
    assert (stopped.value.code, worked) == (1, [])
    assert capsys.readouterr().err == f"{cli.RUNNING}\n"
    cli.main(["CLM-1001"])
    assert worked == ["CLM-1001"]


def test_a_port_the_system_refuses_isnt_called_a_running_agent(monkeypatch):
    class Refused(socket.socket):
        def bind(self, address):
            raise PermissionError(errno.EACCES, "Not permitted")

    monkeypatch.setattr(run_lock.socket, "socket", Refused)
    with pytest.raises(PermissionError):
        cli.main(["CLM-1001"])


def test_command_line(monkeypatch, capsys):
    worked = []
    monkeypatch.setattr(
        cli,
        "work_claim",
        lambda claim_id: worked.append(claim_id) or f"{claim_id}  refer  $0.00",
    )
    cli.main(["CLM-1001"])
    assert capsys.readouterr().out == "CLM-1001  refer  $0.00\n"
    assert worked == ["CLM-1001"]


@pytest.mark.parametrize(
    "args", [[], ["--cap"], ["--cap", "5"], ["CLM-1001", "CLM-1002"]]
)
def test_the_command_needs_one_claim(args, capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.main(args)
    assert stopped.value.code == 2
    assert capsys.readouterr().err == f"{cli.USAGE}\n"


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    luna = main.model("openai/gpt-6-luna", "low")
    assert (luna.model_name, luna.reasoning_effort) == ("openai/gpt-6-luna", "low")
    assert luna.request_timeout == 120
    # Luna has a real "none", which isn't the same as not being told.
    assert main.model("openai/gpt-6-luna", "none").reasoning_effort == "none"
    assert main.model("openrouter/free", "default").reasoning_effort is None


def test_the_command_prints_any_character_when_redirected(monkeypatch):
    # Windows gives redirected output its ANSI code page, such as cp1252.
    redirected = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(redirected, "cp1252"))
    line = "CLM-1001  failed: \u7530\u4e2d \u2014 "
    monkeypatch.setattr(cli, "work_claim", lambda claim_id: line + "\ud83d")
    cli.main(["CLM-1001"])
    sys.stdout.flush()
    # Half of a pair of surrogates has no UTF-8 of its own.
    assert redirected.getvalue().decode("utf-8").strip() == line + "\\ud83d"
