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


def test_get_instructions(client):
    instructions = client.get("/api/instructions").json()
    assert instructions["queue"].startswith("# UnderCover Agent: running the queue")
    assert instructions["claim"].startswith("# UnderCover Agent: working a claim")
    assert "read_section" in instructions["claim"]


def test_run_approves_and_pays_within_the_limit(client):
    stub = script("CLM-1001", "POL-2001", "CUS-3001", "approve", 420.0)
    main.run("CLM-1001", "thread-1", stub)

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
    main.run("CLM-1003", "thread-1", stub)
    system = stub.prompts[0][0]
    assert isinstance(system, SystemMessage)
    assert system.content == client.get("/api/instructions").json()["claim"]


def test_an_approval_over_the_limit_waits_unpaid(client):
    stub = script("CLM-1002", "POL-2002", "CUS-3002", "approve", 1350.0)
    main.run("CLM-1002", "thread-2", stub)

    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["payment"] is None
    steps = client.get("/api/claims/CLM-1002/steps").json()
    assert steps[-1]["content"].startswith("record_decision: ")


def test_the_model_sees_only_its_instructions_and_its_tools(client):
    stub = script(*FIRST_CLAIM, "approve", 420.0)
    main.run("CLM-1001", "thread-1", stub)
    instructions = client.get("/api/instructions").json()["claim"]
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
    assert key not in repr(main.model())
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
        main.run("CLM-1001", "thread-1", looping)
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
    main.run("CLM-1001", "thread-1", stub)
    other = client.get("/api/claims/CLM-1002").json()
    assert other["decision"]["decision"] == "approve"
    assert other["payment"] is None
    assert client.get("/api/claims/CLM-1001").json()["decision"]["decision"] == (
        "decline"
    )


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_run_declines_and_refers(client, decision):
    main.run(
        "CLM-1003", "thread-3", script("CLM-1003", "POL-2003", "CUS-3003", decision, 0)
    )
    claim = client.get("/api/claims/CLM-1003").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == decision
    assert claim["payment"] is None


def test_run_needs_a_waiting_claim():
    main.run(
        "CLM-1003", "thread-3", script("CLM-1003", "POL-2003", "CUS-3003", "refer", 0)
    )
    with pytest.raises(main.BackendError, match="409: Claim CLM-1003 is not waiting"):
        main.run("CLM-1003", "thread-4", StubModel(messages=iter([])))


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
    main.run("CLM-1001", "thread-1", stub)
    assert "pay_claim is not a valid tool" in stub.prompts[1][-1].text
    assert client.get("/api/claims/CLM-1001").json()["payment"] is None
    assert "pay_claim" not in client.get("/api/instructions").text


def test_bad_arguments_go_back_to_the_model(client):
    bad = call("read_section", document="handbook", number="one")
    stub = StubModel(messages=iter([bad, *script(*FIRST_CLAIM, "refer", 0).messages]))
    main.run("CLM-1001", "thread-1", stub)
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
        monkeypatch.setattr(cli, "LOCK_PORT", first.getsockname()[1])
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

    monkeypatch.setattr(cli.socket, "socket", Refused)
    with pytest.raises(PermissionError):
        cli.main(["CLM-1001"])


def test_command_line(monkeypatch, capsys):
    worked = []
    monkeypatch.setattr(
        cli,
        "work_claim",
        lambda claim_id: worked.append(claim_id) or f"{claim_id}  refer  $0.00",
    )
    caps = []
    monkeypatch.setattr(cli, "work_queue", lambda cap=None: caps.append(cap))
    cli.main(["CLM-1001"])
    assert capsys.readouterr().out == "CLM-1001  refer  $0.00\n"
    assert worked == ["CLM-1001"]
    cli.main([])
    cli.main(["--cap", "5"])
    assert caps == [None, 5]


@pytest.mark.parametrize(
    "args", [["--cap"], ["--cap", "0"], ["--cap", "x"], ["--cap", "-1"], ["a", "b"]]
)
def test_command_line_refuses_a_bad_cap(args, capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.main(args)
    assert stopped.value.code == 2
    assert capsys.readouterr().err == f"{cli.USAGE}\n"


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = main.model()
    assert default.model_name == "openai/gpt-6-luna"
    assert default.reasoning_effort == main.reasoning_effort() == "low"
    assert default.request_timeout == 120
    assert main.model_name() == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
    assert main.model().reasoning_effort is None
    assert main.reasoning_effort() is None
    assert main.model_name() == "openrouter/free"


def test_the_command_prints_any_character_when_redirected(monkeypatch):
    # Windows gives redirected output its ANSI code page, such as cp1252.
    redirected = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(redirected, "cp1252"))
    line = "CLM-1001  failed: \u7530\u4e2d \u2014"
    monkeypatch.setattr(cli, "work_claim", lambda claim_id: line)
    cli.main(["CLM-1001"])
    sys.stdout.flush()
    assert redirected.getvalue().decode("utf-8").strip() == line
