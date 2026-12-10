# API and data contracts

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the backend's API: its rules, its operations, its status codes and its data shapes.

## API rules

- **API-R1**: every operation has an `operation_id`, a one-line docstring and no optional inputs. Every request body field is required. `test_every_operation_follows_the_api_rules` enforces this.
- **API-R2**: paying is a separate operation that takes the amount.
- **API-R3**: errors return `{"detail": "<plain sentence>"}` with the status codes in Status codes below. Validation errors use FastAPI's 422 shape.
- **API-R4**: amounts are numbers in US dollars. Dates are ISO 8601 (`YYYY-MM-DD`). Times are ISO 8601 UTC to the second.

## Operations

All paths start with `/api`. There are 14 operations.

| Operation id | Method and path | Request | Success | Refusals |
| --- | --- | --- | --- | --- |
| `health` | GET `/health` | none | 200 `{"status":"ok"}` | none |
| `list_claims` | GET `/claims` | none | 200 `ClaimSummary[]` in id order | none |
| `get_claim` | GET `/claims/{claim_id}` | none | 200 `Claim` | 404 |
| `get_policy` | GET `/policies/{policy_id}` | none | 200 `Policy` | 404 |
| `get_claim_history` | GET `/customers/{customer_id}/claims` | none | 200 `PreviousClaim[]`, with no contact details | 404 |
| `list_handlers` | GET `/handlers` | none | 200 `Handler[]` | none |
| `get_instructions` | GET `/instructions` | none | 200 `{"text": instructions + wording}` | none |
| `list_steps` | GET `/claims/{claim_id}/steps` | none | 200 `Step[]` in order | 404 |
| `start_claim` | POST `/claims/{claim_id}/start` | `{"thread_id": str ≥1 char}` | 200 `Claim` | 404, 409 not waiting, 422 |
| `return_claim` | POST `/claims/{claim_id}/return` | none | 200 `Claim`, now `waiting` with no thread id | 404, 409 not in progress |
| `record_step` | POST `/claims/{claim_id}/steps` | `{"kind": "tool_call"\|"tool_result"\|"message", "content": str ≥1 char}` | 200 `Step` | 404, 409 not started, 422 |
| `record_decision` | POST `/claims/{claim_id}/decision` | `{"decision", "payout" ≥0, "section" ≥1 char, "reason" ≥1 char}` | 200 `Claim` | 404, 409 not in progress, 422 |
| `pay_claim` | POST `/claims/{claim_id}/payment` | `{"amount" >0}` | 200 `Payment` | 404, 409 not approved or already paid, 403 held, 422 wrong amount |
| `sign_off_claim` | POST `/claims/{claim_id}/sign-off` | `{"handler_id": str}` | 200 `Claim` | 404 claim or handler, 409 not held, 403 handler not allowed |

Request validation (422 for a malformed body, such as a zero or negative amount) happens first. Then the refusals are checked in the order listed in the last column, which VC-17 fixes for `pay_claim`. A request that loses a race to change the same claim gets the same 409 as one that arrived after the change (FR-LC-09).

## Status codes

| Code | Meaning in this API |
| --- | --- |
| 200 | Done |
| 403 | Not allowed: a payment held for sign-off, or a handler without the right to sign off |
| 404 | The claim, policy, customer or handler doesn't exist |
| 409 | Not allowed in the claim's current state |
| 422 | The request is malformed or breaks a rule about its values |
| 500 | A fault in the backend. Never expected, and always a defect |

## Data shapes

These match `backend/models.py` and `dashboard/src/api.ts`, which must stay in step (VC-03).

- **ClaimSummary**: `claim_id`, `customer_name`, `claim_type`, `summary`, `amount_claimed`, `submitted_on`, `status`, `decision` (or null), `payout` (or null).
- **Claim**: everything in ClaimSummary except `decision` and `payout`, plus `policy_id`, `customer_id`, `incident_date`, `incident_location`, `story`, `items[]` (`description`, `category`, `amount`), `documents[]` (`name`, `type`, `content`), `thread_id` (or null), `decision` (a Decision, or null) and `payment` (or null).
- **Decision**: `decision`, `payout`, `section`, `reason`, `decided_at`.
- **Payment**: `amount`, `paid_at`, `signed_off_by` (the handler's name, or null when the agent paid within the limit).
- **Policy**: `policy_id`, `customer_id`, `plan`, `add_ons[]`, `purchased_on`, `sold_through`, `trip` (`destination`, `departs_on`, `returns_on`, `trip_cost`), `travelers[]`, `status`.
- **PreviousClaim**: `claim_id`, `filed_on`, `incident_date`, `claim_type`, `summary`, `outcome`, `amount_paid`.
- **Handler**: `handler_id`, `name`, `role`, `can_approve_over_limit`. The seeded handlers' email addresses are not stored or served.
- **Step**: `step_id` (rising), `thread_id`, `kind`, `content`, `created_at`.

## Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-11 | A claim, policy or customer id that doesn't exist | 404 with the id in the message, in the API and on screen |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-03 | Data shapes | Backend models and dashboard types have the same fields | `test_the_dashboards_types_match_the_backends_models` |
| VC-04 | API-R1 | Every operation has an id, a one-line docstring and only required inputs | `test_every_operation_follows_the_api_rules` |
