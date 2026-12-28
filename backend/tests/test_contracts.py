"""The dashboard's types in api.ts have the same fields as the backend's models."""

import re
from pathlib import Path

API_TS = Path(__file__).resolve().parents[2] / "dashboard" / "src" / "api.ts"

# Each dashboard interface and the backend model it mirrors.
INTERFACES = {
    "ClaimSummary": "ClaimSummary",
    "Item": "Item",
    "ClaimDocument": "Document",
    "Decision": "Decision",
    "SignOff": "SignOff",
    "Payment": "Payment",
    "Claim": "Claim",
    "Policy": "Policy",
    "PreviousClaim": "PreviousClaim",
    "Handler": "Handler",
    "Step": "Step",
    "Run": "Run",
    "RunClaim": "RunClaim",
    "HeldPayout": "HeldPayout",
    "RunSummary": "RunSummary",
    "Dispatch": "Dispatch",
    "Measures": "Measures",
    "Grade": "Grade",
    "EvaluationSummary": "EvaluationSummary",
    "EvaluationClaim": "EvaluationClaim",
    "Evaluation": "Evaluation",
    "Configuration": "Configuration",
    "ConfigurationVersion": "ConfigurationVersion",
    "DiffLine": "DiffLine",
    "RecipeDiff": "RecipeDiff",
    "ConfigurationDiff": "ConfigurationDiff",
    "AllowedModel": "AllowedModel",
    "Objectives": "Objectives",
    "Margins": "Margins",
    "Settings": "Settings",
    "SettingsRecord": "SettingsRecord",
    "PlatformSettings": "PlatformSettings",
    "Recipe": "Recipe",
    "Scores": "Scores",
    "VersionScores": "VersionScores",
    "ProposalSummary": "ProposalSummary",
    "Proposal": "Proposal",
    "RoundEvaluation": "RoundEvaluation",
    "RoundCost": "RoundCost",
    "Round": "Round",
}


def interface_fields(source: str) -> dict[str, set[str]]:
    """Map each exported interface to its top-level field names, and inline
    object fields to their own names, such as Policy.trip. An interface that
    extends another has its fields too."""
    found: dict[str, set[str]] = {}
    for match in re.finditer(r"export interface (\w+)(?: extends (\w+))? \{", source):
        name, depth, parent = match.group(1), 1, [match.group(1)]
        found[name] = set(found.get(match.group(2) or "", set()))
        for line in source[match.end() :].splitlines():
            field = re.match(r"\s*(\w+)\??:", line)
            if field:
                found.setdefault(parent[-1], set()).add(field.group(1))
            if line.rstrip().endswith("{"):
                depth += 1
                parent.append(f"{parent[-1]}.{field.group(1)}" if field else "")
            elif line.strip().startswith("}"):
                depth -= 1
                parent.pop()
            if depth == 0:
                break
    return found


def test_the_dashboards_types_match_the_backends_models(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    fields = interface_fields(API_TS.read_text(encoding="utf-8"))
    for interface, model in INTERFACES.items():
        assert fields[interface] == set(schemas[model]["properties"]), interface
    assert fields["Policy.trip"] == set(schemas["Trip"]["properties"])
