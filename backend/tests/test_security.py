"""The handlers' decisions and the claims manual stay out of the system."""

import json
import re
from pathlib import Path

from backend.database import DATA
from backend.tests.test_evaluations import create
from backend.tests.test_workflow import decide, start

ROOT = Path(__file__).resolve().parents[2]

# Fields that appear only in data/evals/, never in the backend's records.
EVAL_ONLY_FIELDS = (
    "calculation",
    "difficulty",
    "failure_class",
    "needs",
    "tone",
    "tiny",
    "over_approval_limit",
    "decided_on",
    "reference",
    "tests",
)


def product_sources() -> list[Path]:
    """The backend's and the agent's own Python files, without their tests."""
    return [
        path
        for folder in ("backend", "agent")
        for path in (ROOT / folder).rglob("*.py")
        if "tests" not in path.parts
    ]


def test_only_one_file_names_the_answer_key_and_nothing_imports_scoring():
    """That file reads it for the seed, and scores evaluations with it. The agent's
    code can only create an evaluation, never ask for one's results."""
    named = r"evals|\blabels\b|held_out_claims|handler_decision|handler_payout"
    for path in product_sources():
        source = path.read_text(encoding="utf-8")
        if path.name not in ("evaluations.py", "models.py"):
            assert not re.search(named, source, re.I), path.name
        if path.parent.name == "agent":
            asked = re.findall(r'"(\w+)", f?"/api/evaluations([^"]*)"', source)
            assert set(asked) <= {("POST", "")}, path.name
        assert not re.search(r"^\s*(from|import) scoring\b", source, re.M), path.name


def every_response(client) -> list[str]:
    """Every read the API offers, for every claim, after the queue is decided."""
    texts = [
        client.get(path).text for path in ("/api/claims", "/api/signed-in-handler")
    ]
    texts.append(client.get("/api/configurations/current").text)
    for summary in client.get("/api/claims").json():
        claim = client.get(f"/api/claims/{summary['claim_id']}").json()
        texts.append(json.dumps(claim))
        texts.append(client.get(f"/api/claims/{claim['claim_id']}/steps").text)
        texts.append(client.get(f"/api/policies/{claim['policy_id']}").text)
        texts.append(client.get(f"/api/customers/{claim['customer_id']}/claims").text)
    return texts


def test_no_response_or_step_holds_the_handlers_decisions(client):
    for summary in client.get("/api/claims").json():
        start(client, summary["claim_id"])
        client.post(
            f"/api/claims/{summary['claim_id']}/steps",
            json={"kind": "message", "content": "Working."},
        )
        decide(client, summary["claim_id"], "refer", 0)
    texts = every_response(client)
    for field in EVAL_ONLY_FIELDS:
        assert not [text for text in texts if f'"{field}"' in text], field
    handlers_reasons = [
        decision["reason"]
        for decision in json.loads(
            (DATA / "evals" / "decisions.json").read_text(encoding="utf-8")
        )
    ]
    leaked = sum(reason in text for reason in handlers_reasons for text in texts)
    assert leaked == 0


def test_the_held_out_claims_reasons_go_nowhere_but_the_judge(client, asked, caplog):
    records = json.loads(
        (DATA / "evals" / "held_out_decisions.json").read_text(encoding="utf-8")
    )
    reasons = [record["reason"] for record in records]
    evaluation = create(client, "held_out")
    for claim_id in evaluation["claim_ids"]:
        start(client, claim_id)
        decide(client, claim_id, "refer", 0)
    client.post(f"/api/runs/{evaluation['run_id']}/finish")
    assert sorted(state["handler"]["reason"] for state in asked) == sorted(reasons)

    texts = every_response(client)
    for claim_id in evaluation["claim_ids"]:
        texts.append(client.get(f"/api/claims/{claim_id}").text)
        texts.append(client.get(f"/api/claims/{claim_id}/steps").text)
    paths = [
        path.format(version=1, run_id=evaluation["run_id"], document="manual", number=9)
        for path, operations in client.get("/openapi.json").json()["paths"].items()
        if "get" in operations
        and not re.search("(claim|policy|customer|round|proposal)_id", path)
    ]
    texts += [caplog.text, *(client.get(path).text for path in paths)]
    assert f"/api/evaluations/{evaluation['run_id']}" in paths
    leaked = sum(reason in text for reason in reasons for text in texts)
    assert leaked == 0


def test_the_instructions_hold_no_whole_document(client):
    instructions = client.get("/api/configurations/current").json()["instructions"]
    headings = [
        line
        for name in ("policy_wording.md", "claims_manual.md")
        for line in (DATA / name).read_text(encoding="utf-8").splitlines()
        if line.startswith("## ")
    ]
    assert len(headings) == 26
    assert not [heading for heading in headings if heading in instructions]
