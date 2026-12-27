"""How many trips to the database one claim takes. Each is a trip over the internet
on Supabase, and 25 claims share four connections (NFR-PERF-01)."""

import pytest
from sqlalchemy import event

import backend.main
from agent import main
from agent.tests.test_agent import StubModel
from backend.database import engine

MOST_TRIPS = 60
LINE = {"description": "Hotel, meals and taxis", "amount": 420, "kind": "expense"}


@pytest.fixture
def trips(monkeypatch):
    """Every trip to the database: each statement, and the start and the end of each
    transaction. A request with no transaction has only its statements."""
    # The backend asks this once, when it starts. Here it starts for each request.
    monkeypatch.setattr(backend.main, "is_seeded", lambda: True)
    seen = []

    def in_transaction(db):
        options = db.get_execution_options()
        return options.get("isolation_level") != "AUTOCOMMIT"

    def statement(db, cursor, text, *_):
        seen.append(text)

    def boundary(db):
        if in_transaction(db):
            seen.append("BEGIN or COMMIT")

    store = engine()
    event.listen(store, "before_cursor_execute", statement)
    event.listen(store, "begin", boundary)
    event.listen(store, "commit", boundary)
    return seen


def test_a_claim_makes_few_trips_to_the_database(client, trips, tool_calls):
    model = StubModel(
        messages=iter(
            [
                tool_calls(("get_claim", {})),
                tool_calls(
                    ("get_policy", {"policy_id": "POL-2001"}),
                    ("get_claim_history", {"customer_id": "CUS-3001"}),
                    ("list_sections", {}),
                ),
                tool_calls(
                    ("read_section", {"document": "wording", "number": 4}),
                    ("read_section", {"document": "wording", "number": 10}),
                    ("read_section", {"document": "manual", "number": 3}),
                ),
                tool_calls(
                    ("calculate_payout", {"benefit": "trip_delay", "lines": [LINE]})
                ),
                tool_calls(
                    (
                        "record_decision",
                        {
                            "decision": "approve",
                            "payout": 420.0,
                            "section": "Section 3, Trip Delay",
                            "reason": "Covered.",
                        },
                    )
                ),
            ]
        )
    )
    line = main.work_claim("CLM-1001", model)
    assert line == "CLM-1001  approve  $420.00  paid"
    assert len(client.get("/api/claims/CLM-1001/steps").json()) == 19
    assert len(trips) <= MOST_TRIPS
