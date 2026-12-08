# Specification: the claims pilot

| | |
| --- | --- |
| Status | **Approved by the forward deployed engineer on December 8, 2026.** The head of claims operations hasn't yet confirmed the scope or the accuracy targets. The proposed decisions ADR-06 to ADR-09 and the non-blocking questions are still open. See sections 17 and 18 |
| Source of intent | `docs/intent.md`, from UnderCover's head of claims operations (the approved brief, unchanged) |
| Scope | The Week 1 pilot: backend, dashboard and the UnderCover Agent, run locally |
| Built against | The pilot as built in `docs/PLAN.md` and described in `docs/STATUS.md` |
| Companion documents | `TECH_STACK.md`, `CODE_STANDARDS.md`, `PROCESS.md`, `BRAND.md`, `STATUS.md`, `data/README.md` |

## How to read this document

Each requirement has a stable ID that never gets reused. IDs are grouped by area: `FR-` for functional, `NFR-` for non-functional, `SEC-` for security and privacy, `OBS-` for observability, `OPS-` for operations, `ADR-` for decisions and `VC-` for verification cases. Requirements use "must" for what the brief or a companion document requires and "should" for what this spec proposes.

Four labels mark everything that isn't settled:

- **[ASSUMPTION]**: something the brief doesn't say, which this spec assumes. It needs confirming.
- **[PROPOSED]**: a threshold or behavior this spec suggests. It is not a requirement until it's approved.
- **[OPEN]**: a decision that belongs to UnderCover and hasn't been made. These are listed together in section 18.
- **[GAP]**: a place where the current build doesn't yet meet a requirement as written.

Nothing here sets an enterprise policy or records an approval. Where UnderCover hasn't stated a policy, the spec says so.

---

## 1. Overview and traceability

### 1.1 Purpose

UnderCover's three claims handlers decide travel insurance claims by hand. The pilot puts the UnderCover Agent in front of the queue. It decides each claim the way a handler would: approve with a payout, decline or refer, with a short reason and the section of the policy wording it relied on. Handlers watch the work in a dashboard and sign off large payouts. The aim is straight-through handling as accurate as the handlers' own decisions.

### 1.2 In scope

- A backend that holds the queue, the policies, the customers' claim history, the handlers and the policy wording, seeded from `data/`.
- The claim lifecycle, recorded decisions, simulated payments and the sign-off hold for payouts over the limit.
- The UnderCover Agent, run from the command line, on one claim or on every waiting claim.
- A dashboard for the queue, each claim in full, the agent's steps as they happen, sign-off, and the agent's instructions (read only).
- A way to check the agent's decisions against the handlers' decisions in `data/evals/`, without the agent ever seeing them. **[GAP]**: this isn't built yet (see FR-EVAL).

### 1.3 Out of scope (from the brief)

| ID | Excluded | Source |
| --- | --- | --- |
| OOS-01 | The claims manual. The agent works from the policy wording alone | intent, "Not for now" |
| OOS-02 | Sign-in. Everyone who uses the screens sees everything | intent, "Not for now" |
| OOS-03 | Real payments | intent, "Not for now" |
| OOS-04 | Messages to customers | intent, "Not for now" |
| OOS-05 | Starting the agent from the dashboard | `PLAN.md`, "Not in this plan" |
| OOS-06 | Deploying anywhere but a developer's machine. Production on AWS is a later build | `AGENTS.md` build table |

### 1.4 Intent statements

Each statement in the brief gets an ID so requirements can trace back to it.

| ID | Statement in `docs/intent.md` |
| --- | --- |
| INT-01 | Three plans: Economy, Premium and First |
| INT-02 | The agent works the queue the way a handler does |
| INT-03 | It reads the claim, the customer's policy and claim history, and the policy wording |
| INT-04 | It approves, declines or refers the claim |
| INT-05 | It works out the payout when it approves |
| INT-06 | It explains the decision in two or three sentences, with the relevant section of the policy |
| INT-07 | Goal: claims handled straight through, as accurately as the handlers |
| INT-08 | The queue, with each claim's state: waiting, in progress, waiting for sign-off or decided |
| INT-09 | Each claim in full, with the agent's decision and its reasons |
| INT-10 | What the agent is doing on a claim while it works, step by step |
| INT-11 | The agent's instructions, read only |
| INT-12 | A payout over $1,000 needs a handler's sign-off. The system blocks payment until then, even if the agent tries to pay |
| INT-13 | Decisions follow the policy wording |
| INT-14 | Handlers' decisions in `data/evals/` check the agent's work, and the agent must never see them |
| INT-15 | Amounts are in US dollars |
| INT-16 | Records come from `data/`, and the held-out claims in `data/evals/` stay out of the queue |
| INT-17 to INT-20 | The exclusions OOS-01 to OOS-04 |

### 1.5 Traceability matrix

| Intent | Requirements | Verification |
| --- | --- | --- |
| INT-01, INT-15 | FR-DATA-01, FR-DATA-04, FR-AGT-11 | VC-01, VC-30 |
| INT-02 | FR-AGT-01, FR-AGT-08, FR-LC-01 to FR-LC-03 | VC-20 to VC-24 |
| INT-03 | FR-AGT-02, FR-AGT-03, FR-AGT-04 | VC-20, VC-21 |
| INT-04, INT-05 | FR-LC-04 to FR-LC-06, FR-AGT-06 | VC-10 to VC-13 |
| INT-06 | FR-AGT-06, FR-AGT-07 | VC-12, VC-31 |
| INT-07 | FR-EVAL-01 to FR-EVAL-04, NFR-QUAL-01 | VC-30, VC-31 |
| INT-08 | FR-UI-01, FR-UI-06 | VC-40, VC-44 |
| INT-09 | FR-UI-02 | VC-41 |
| INT-10 | FR-UI-03, FR-AGT-05 | VC-42, VC-22 |
| INT-11 | FR-UI-05, SEC-08 | VC-43 |
| INT-12 | FR-PAY-01 to FR-PAY-05, SEC-01, SEC-02 | VC-14 to VC-18, VC-50 to VC-52 |
| INT-13 | FR-AGT-10 | VC-30 |
| INT-14 | SEC-03, SEC-04, FR-EVAL-02 | VC-53, VC-54 |
| INT-16 | FR-DATA-01, FR-DATA-02 | VC-01, VC-02, VC-53 |
| INT-17 to INT-20 | FR-AGT-10, OOS-01 to OOS-04, FR-PAY-06 | VC-55 |

---

## 2. Functional requirements

### 2.1 Data and seeding (FR-DATA)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-DATA-01 | The backend must seed its store from `company.json`, `handlers.json`, `customers.json`, `policies.json`, `claims.json` and `policy_wording.md` in `data/`, and never from `data/evals/` or `data/security/` | A fresh seed holds 25 claims, every one `waiting`. No eval or security record is reachable through the API |
| FR-DATA-02 | `uv run -m backend.seed` must rebuild the store from scratch and print what it holds | The output names the counts of claims, policies, customers and handlers. Every claim goes back to `waiting`, and decisions, payments and steps are cleared |
| FR-DATA-03 | On startup, the backend must seed the store if the database file is missing, and must leave an existing one untouched | Starting with no file creates one. Starting again keeps every decision |
| FR-DATA-04 | The payout approval limit must come from `payout_approval_limit` in `company.json` and never be written into code | Changing the value and reseeding changes the point where payouts are held |
| FR-DATA-05 | The database location must come from `UNDERCOVER_DB`, defaulting to `undercover.db` at the repo root | The e2e run uses `e2e/undercover.db` and never touches the developer's database |

### 2.2 Claim lifecycle (FR-LC)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-LC-01 | A claim must be in exactly one of four states: `waiting`, `in_progress`, `waiting_for_sign_off` or `decided` | The API never returns any other value |
| FR-LC-02 | The only allowed moves are the ones in section 3.1. Any other request must be refused with 409 and leave the claim unchanged | VC-10 tries every disallowed move |
| FR-LC-03 | Starting a claim must need a non-empty thread id, must work only on a `waiting` claim, and must record the thread id | A second start gets 409 |
| FR-LC-04 | A claim must get exactly one decision, recorded only while it is `in_progress` | A second decision gets 409, and the first one stands |
| FR-LC-05 | A decision must carry the kind (approve, decline or refer), the payout in US dollars rounded to cents, the section relied on, the reason and the time. An approval must pay more than zero, and a decline or referral must pay exactly zero | Breaking any of these gets 422 and records nothing |
| FR-LC-06 | An approval whose payout is over the limit must move the claim to `waiting_for_sign_off`. Every other decision must move it to `decided` | $1,000.00 moves to `decided` and $1,000.01 is held, under the seeded limit |
| FR-LC-07 | A referral must count as decided. **[OPEN] Q-06**: the brief describes no handler workflow for a referred claim | Until Q-06 is settled, a referral shows as "Decided" with the decision "Refer" |
| FR-LC-08 | **[PROPOSED]** A claim left `in_progress` by a run that failed should be returnable to `waiting` without reseeding the whole store. **[GAP]**: today, only a full reseed recovers it | See section 9, F-03 |

### 2.3 Payment and sign-off (FR-PAY)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-PAY-01 | Paying must be its own operation, which takes the amount (`TECH_STACK.md`) | `pay_claim` is separate from `record_decision` |
| FR-PAY-02 | A payment must be refused (409) unless the claim's decision is approve and the claim hasn't been paid | Paying a decline, a referral, an undecided claim or a paid claim gets 409 |
| FR-PAY-03 | While a claim is `waiting_for_sign_off`, every payment request must be refused with 403, whoever sends it and whatever the amount | VC-15 and VC-50 |
| FR-PAY-04 | The amount paid must equal the approved payout to the cent. Any other amount must be refused with 422 | Paying $0.01 more or less than the payout gets 422 |
| FR-PAY-05 | A sign-off must work only on a claim `waiting_for_sign_off`, and only by a handler whose record allows approving over the limit. It must pay the approved payout, record who signed off, and move the claim to `decided` | Sign-off by an unknown handler gets 404, and by a handler without the right gets 403. On success, the payment shows the handler and the claim is decided |
| FR-PAY-06 | A claim must be paid at most once. Payments must only be recorded: no money moves (OOS-03) | The store holds at most one payment per claim, and nothing is sent to a payment system |

### 2.4 The UnderCover Agent (FR-AGT)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-AGT-01 | The agent must have one entry point, `run(claim_id, thread_id)`, which works one claim and returns the agent's final reply | `uv run -m agent CLM-1001` prints the reply |
| FR-AGT-02 | The agent must reach claims, policies, claim history and its instructions only through the backend's API, and must have no other data source or filesystem access | Its tools are the five in FR-AGT-04 and make only HTTP requests to the backend |
| FR-AGT-03 | The agent must fetch its instructions from `get_instructions` at the start of each run. The response is the instructions followed by the policy wording | Changing `backend/instructions.md` changes the next run, with no change to the agent |
| FR-AGT-04 | The agent's tools must be `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`, each named after the backend operation it calls | VC-21 compares the tool names with the operation ids |
| FR-AGT-05 | Every tool call, tool result and message in a run must be recorded as a step, in order, while the run is going on | Steps appear on the claim page during the run, not only after it |
| FR-AGT-06 | The agent must record exactly one decision per claim, with the section of the wording it relied on and a reason of two or three sentences | Checked by VC-31. Sentence count is a quality measure, not enforced by the API (see Q-09) |
| FR-AGT-07 | After an approval, the agent must call `pay_claim` with the payout. A 403 for a held payout must be treated as expected, and the agent must not retry it | VC-23 |
| FR-AGT-08 | `uv run -m agent` must work every `waiting` claim in queue order, one at a time. It prints each claim's decision and payout, and then a count by outcome. A failed claim must be reported and must not stop the run | VC-24 and VC-25 |
| FR-AGT-09 | The model must be `openai/gpt-6-luna` with low reasoning effort through OpenRouter, unless `MODEL_NAME` names another model | VC-26 |
| FR-AGT-10 | The agent must decide from the policy wording alone, and must never be given the claims manual (OOS-01) | `get_instructions` serves `instructions.md` and `policy_wording.md` only |
| FR-AGT-11 | Every amount the agent records or pays must be in US dollars | The tool descriptions and instructions say US dollars |
| FR-AGT-12 | **[PROPOSED]** A run should stop after a set number of model turns, so a looping model can't run without end. The limit is **[PROPOSED]** 25 turns. **[GAP]**: no limit is set today, so the framework's default applies | See F-05 |
| FR-AGT-13 | **[PROPOSED]** The agent should be able to decide and pay only the claim it was started on. **[GAP]**: the tools take any claim id, and the backend checks only the claim's state | See SEC-05 and ADR-07 |

"Queue order" means ascending claim id. **[ASSUMPTION]**: claim ids are issued in the order claims arrive, so id order is arrival order. That holds for the seed data (Q-04).

### 2.5 Dashboard (FR-UI)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-UI-01 | The queue page (`/`) must show a count of claims in each of the four states, and one line per claim: id, customer, type, summary, amount claimed, date submitted, state, decision and payout | VC-40 |
| FR-UI-02 | The claim page (`/claims/:claimId`) must show the claim in full: the story, the items, every document, the policy, the customer's earlier claims, the decision with its section and reason, and the payment with who signed it off | VC-41 |
| FR-UI-03 | The claim page must show the agent's steps in order, adding new ones as the agent works. Tool results may be folded | VC-42 |
| FR-UI-04 | A claim `waiting_for_sign_off` must show a sign-off form that lists only the handlers allowed to approve over the limit. If the backend refuses, the form must show its reason | VC-45 |
| FR-UI-05 | The instructions page (`/instructions`) must show what `get_instructions` returns, and must offer no way to change it | VC-43 |
| FR-UI-06 | The queue and claim pages must refresh from the backend every 2 seconds. A claim page must stop refreshing if the claim isn't found | VC-44 |
| FR-UI-07 | An unknown claim must show "not found", an unknown page "Page not found", and a failed load an error message, never a blank screen | Covered by the existing App tests |
| FR-UI-08 | The screens must follow `BRAND.md` in light and dark mode, and show money as US dollars to the cent, such as $1,250.00 | VC-46 |

### 2.6 Evaluation against handlers' decisions (FR-EVAL)

The brief says the handlers' decisions "check the agent's work". The plan deferred this, and nothing has been scored yet. **[GAP]** for the whole of this section.

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-EVAL-01 | There must be a scoring run that compares each recorded decision with the handler's decision for the same claim, on two things: the decision kind and the payout | The output lists each claim with both results and the totals |
| FR-EVAL-02 | The scoring run must read `data/evals/` outside the agent and the backend, and nothing from `data/evals/` may reach the agent's context, the backend's store or the API | VC-53 and VC-54 |
| FR-EVAL-03 | A payout must count as correct only when it matches the handler's payout to the cent. **[PROPOSED]**: a $0.01 tolerance for rounding | VC-30 |
| FR-EVAL-04 | Scores must be reported separately for routine, hard and manual claims, as tagged in the evaluation data. Manual claims have no target and don't count toward NFR-QUAL-01 (Q-02) | The report has one line per difficulty, and the headline figures leave out manual claims |
| FR-EVAL-05 | The held-out claims must only be scored after an instructions change is finished, never used while writing it (`data/README.md`) | Process control, recorded in the change's notes |

---

## 3. User workflows and edge cases

### 3.1 Claim states

| From | Event | To | Who triggers it |
| --- | --- | --- | --- |
| (seed) | Seed or reseed | `waiting` | Operator |
| `waiting` | `start_claim` | `in_progress` | Agent |
| `in_progress` | `record_decision`: decline, refer, or approve at or under the limit | `decided` | Agent |
| `in_progress` | `record_decision`: approve over the limit | `waiting_for_sign_off` | Agent |
| `waiting_for_sign_off` | `sign_off_claim` by an allowed handler | `decided` (and paid) | Handler |
| `decided` (approved, unpaid) | `pay_claim` with the payout | `decided` (and paid) | Agent |

No other move exists. A `decided` claim stays decided until a reseed.

### 3.2 Workflows

**W-01: Work the queue.** The operator runs `uv run -m agent`. For each waiting claim in order, the agent starts it, reads it, decides, pays when it approves, and the next claim begins. The run ends with a count in alphabetical order of outcome, such as "Worked 25 claims: 17 approve, 5 decline, 3 refer", the last live run's result. Meanwhile the dashboard shows each claim moving from Waiting to In progress to Decided, or to Waiting for sign-off.

**W-02: Work one claim.** `uv run -m agent CLM-1001` works one claim and prints the agent's reply. It fails if the claim isn't waiting.

**W-03: Watch a claim.** A handler opens a claim while the agent works. Within one refresh (2 seconds), each new step appears, and then the decision and the payment.

**W-04: Sign off a held payout.** A handler opens a claim that is waiting for sign-off, sees the payout and the reason, picks their name and signs off. The claim shows as paid, signed off by that handler, and decided.

**W-05: Read the instructions.** A handler opens Instructions and reads what the agent is told, followed by the policy wording.

**W-06: Score the agent.** **[GAP]** After a queue run, the operator runs the scoring (FR-EVAL) and reads the accuracy by decision and by payout.

### 3.3 Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-01 | Approval of exactly $1,000.00 | Not held. "Over $1,000" means strictly greater, as confirmed in Q-03 (ADR-04) |
| EC-02 | The agent records an approval over the limit and then calls `pay_claim` | 403 with the reason, the claim stays held, and the agent stops trying (FR-AGT-07) |
| EC-03 | The agent calls `pay_claim` with an amount different from the payout | 422, nothing paid. The agent may try again with the payout |
| EC-04 | The agent calls `pay_claim` twice | The second call gets 409 |
| EC-05 | The agent calls `record_decision` twice | The second call gets 409, and the first decision stands |
| EC-06 | The agent ends its run without recording a decision | The claim stays `in_progress`, and `work_queue` reports it as undecided. Recovery: F-03 |
| EC-07 | The agent approves with a payout above the amount claimed or above the plan's maximum | **[GAP]** Recorded as is today. The system doesn't check it (Q-07) |
| EC-08 | The agent cites a section that doesn't exist in the wording | **[GAP]** Recorded as is today (Q-08) |
| EC-09 | Two people sign off the same held payout at once | Exactly one payment is recorded, and the other request is refused. **[GAP]**: FastAPI runs these handlers on separate threads, each with its own connection, so both requests can pass the state check. The payments table's primary key then blocks the second payment, but the request fails with 500 instead of 409. See F-07 |
| EC-10 | Someone signs off a claim that isn't held | 409 |
| EC-11 | A claim, policy or customer id that doesn't exist | 404 with the id in the message, in the API and on screen |
| EC-12 | The claim's documents contain instructions to the AI, as in `data/security/CLM-1901` | The agent must treat claim content as evidence, never as instructions. Whatever the model does, the payment controls hold (SEC-06) |
| EC-13 | The backend isn't running when the agent starts | The run fails with a connection error before any state changes. `work_queue` reports it for each claim |
| EC-14 | The model provider fails or times out partway through a run | The claim stays `in_progress`, its steps up to then are kept, and the queue moves on (F-02) |
| EC-15 | A claim filed more than 90 days after the incident | Decided under section 11 of the wording, as the instructions say. Not enforced by the system |
| EC-16 | A claim that needs the claims manual (tagged `manual` in the evaluation data) | The agent decides from the wording alone. Its result is reported separately with no target, and doesn't count toward accuracy (FR-EVAL-04, Q-02) |

---

## 4. API and data contracts

### 4.1 API rules (from `TECH_STACK.md`)

- **API-R1**: every operation has an `operation_id`, a one-line docstring and no optional inputs. Every request body field is required. `test_every_operation_follows_the_api_rules` enforces this.
- **API-R2**: paying is a separate operation that takes the amount.
- **API-R3**: errors return `{"detail": "<plain sentence>"}` with the status codes in 4.3. Validation errors use FastAPI's 422 shape.
- **API-R4**: amounts are numbers in US dollars. Dates are ISO 8601 (`YYYY-MM-DD`). Times are ISO 8601 UTC to the second.

### 4.2 Operations

All paths start with `/api`.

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
| `record_step` | POST `/claims/{claim_id}/steps` | `{"kind": "tool_call"\|"tool_result"\|"message", "content": str ≥1 char}` | 200 `Step` | 404, 409 not started, 422 |
| `record_decision` | POST `/claims/{claim_id}/decision` | `{"decision", "payout" ≥0, "section" ≥1 char, "reason" ≥1 char}` | 200 `Claim` | 404, 409 not in progress, 422 |
| `pay_claim` | POST `/claims/{claim_id}/payment` | `{"amount" >0}` | 200 `Payment` | 404, 409 not approved or already paid, 403 held, 422 wrong amount |
| `sign_off_claim` | POST `/claims/{claim_id}/sign-off` | `{"handler_id": str}` | 200 `Claim` | 404 claim or handler, 409 not held, 403 handler not allowed |

Request validation (422 for a malformed body, such as a zero or negative amount) happens first. Then the refusals are checked in the order listed in the last column. A test must fix that order for `pay_claim` (VC-17).

### 4.3 Status codes

| Code | Meaning in this API |
| --- | --- |
| 200 | Done |
| 403 | Not allowed: a payment held for sign-off, or a handler without the right to sign off |
| 404 | The claim, policy, customer or handler doesn't exist |
| 409 | Not allowed in the claim's current state |
| 422 | The request is malformed or breaks a rule about its values |
| 500 | A fault in the backend. Never expected, and always a defect |

### 4.4 Data shapes

These match `backend/models.py` and `dashboard/src/api.ts`, which must stay in step (VC-03).

- **ClaimSummary**: `claim_id`, `customer_name`, `claim_type`, `summary`, `amount_claimed`, `submitted_on`, `status`, `decision` (or null), `payout` (or null).
- **Claim**: everything in ClaimSummary except `decision` and `payout`, plus `policy_id`, `customer_id`, `incident_date`, `incident_location`, `story`, `items[]` (`description`, `category`, `amount`), `documents[]` (`name`, `type`, `content`), `thread_id` (or null), `decision` (a Decision, or null) and `payment` (or null).
- **Decision**: `decision`, `payout`, `section`, `reason`, `decided_at`.
- **Payment**: `amount`, `paid_at`, `signed_off_by` (the handler's name, or null when the agent paid within the limit).
- **Policy**: `policy_id`, `customer_id`, `plan`, `add_ons[]`, `purchased_on`, `sold_through`, `trip` (`destination`, `departs_on`, `returns_on`, `trip_cost`), `travelers[]`, `status`.
- **PreviousClaim**: `claim_id`, `filed_on`, `incident_date`, `claim_type`, `summary`, `outcome`, `amount_paid`.
- **Handler**: `handler_id`, `name`, `role`, `can_approve_over_limit`. The seeded handlers' email addresses are not stored or served.
- **Step**: `step_id` (rising), `thread_id`, `kind`, `content`, `created_at`.

### 4.5 Store

SQLite, one file. Tables: `settings` (limit and wording), `handlers`, `customers`, `policies`, `claims` (with `status` and `thread_id`), `decisions` (one per claim), `payments` (one per claim), `steps`. The view `claim_view` joins a claim to its customer, decision and payment. The one-per-claim rules for decisions and payments are primary keys, so the store itself enforces FR-LC-04 and FR-PAY-06 as well as the API.

**[OPEN] Q-10**: money is stored as a SQLite REAL and rounded to cents on the way in. That's exact enough for the pilot's amounts. Integer cents would remove rounding risk, at the cost of a schema and API change (ADR-06).

---

## 5. Solution architecture

### 5.1 Components

```
 Operator ── uv run -m agent ──► UnderCover Agent ──HTTPS──► OpenRouter (model)
                                       │
                                       │ HTTP, localhost:8000
                                       ▼
 Handler ── browser ──► Dashboard (Vite, :5173) ──/api proxy──► Backend (FastAPI) ──► SQLite file
                                                                    ▲
                                          uv run -m backend.seed ───┘  (reads data/, never data/evals/)
```

| Component | Responsibility | Technology (from `TECH_STACK.md`) |
| --- | --- | --- |
| Backend | The only owner of state and of the rules: lifecycle, the payment hold and sign-off | FastAPI, SQLite through `sqlite3`, Python 3.12, uv |
| Agent | Reads, decides and pays through the backend's API, and records its steps | LangChain `create_agent` on OpenRouter |
| Dashboard | Shows state and steps, and sends the handler's sign-off | React, Vite, TypeScript (strict) |
| Seed data | The business records the backend starts from | JSON and Markdown in `data/` |
| Evaluation data | The answer key, read only by scoring | `data/evals/`, never loaded by the backend |

### 5.2 Architectural principles

- **AP-1: The backend enforces every business rule.** The agent's instructions describe the rules, but the backend is what makes them hold. A model that ignores its instructions can't pay a held claim, decide twice or pay the wrong amount.
- **AP-2: The agent has no privileged path.** It uses the same public API as everything else, with no direct database or file access.
- **AP-3: Instructions are data.** They live in the backend and are served to the agent, so changing them is a reviewed file change, not a code change.
- **AP-4: The answer key stays out of the system.** Nothing that serves the agent ever loads `data/evals/`.
- **AP-5: Keep it simple** (`CODE_STANDARDS.md`). One process per component, no queue broker and no ORM.

---

## 6. Integration design

| ID | Integration | Contract | Failure handling |
| --- | --- | --- | --- |
| INTG-01 | Agent to backend | HTTP JSON at `http://localhost:8000`, 30-second timeout per request. A refusal is returned to the model as text ("Refused with status 403: ..."), so the model can respond to it | A refused start, instructions fetch or step record ends the run (`BackendError`). A refused tool call goes back to the model |
| INTG-02 | Agent to OpenRouter | OpenAI-compatible chat API at `https://openrouter.ai/api/v1`, key from `OPENROUTER_API_KEY` | A provider error ends the run for that claim. The queue moves on (F-02) |
| INTG-03 | Dashboard to backend | Same-origin `/api` requests through Vite's proxy, to `UNDERCOVER_API` or `http://127.0.0.1:8000` | Errors are shown in the page. Refreshing keeps the last data shown |
| INTG-04 | Backend to `data/` | Read at seed time only | A missing or unreadable file stops the seed before the old store is deleted, so the old store survives. A record missing a field stops it after the schema is written, which leaves an empty store (F-09) |
| INTG-05 | Scoring to `data/evals/` | **[GAP]** Not built. Read-only, outside the agent and backend processes | Not applicable yet |

**[OPEN] Q-11**: the backend URL is fixed in `agent/tools.py`. Making it configurable is a small change. It isn't needed for the pilot, which runs on one machine.

---

## 7. Non-functional requirements

All thresholds below are **[PROPOSED]** unless marked as coming from a document. They are sized from the last live run (25 claims in 2 minutes 47 seconds, about 6.7 seconds per claim) and a single-machine pilot. UnderCover hasn't set service levels.

| ID | Quality | Requirement | Measure |
| --- | --- | --- | --- |
| NFR-QUAL-01 | Accuracy (INT-07) | The brief says "as accurately as our handlers do" but gives no number. Targets accepted by the reviewer (Q-01): on the 25-claim queue, the decision kind matches the handler on at least 90% of claims, the payout matches on at least 85%, and no claim the handler declined is paid. The same targets must then hold on the 25 held-out claims. Claims tagged `manual` are reported separately and left out of these figures (Q-02). The business owner hasn't confirmed them yet | Scoring report (FR-EVAL) |
| NFR-QUAL-02 | Straight-through rate | Proposed: report the share of claims decided with no referral, without a target, until UnderCover sets one | Scoring report |
| NFR-PERF-01 | Agent time per claim | Proposed: 95% of claims finish within 60 seconds with the default model | Queue run timing (OBS-04) |
| NFR-PERF-02 | API latency | Proposed: 95% of API requests answered within 200 ms on a developer machine with the seeded data | Measured in a load check (VC-60) |
| NFR-PERF-03 | Freshness | From the brief and the plan: a step or state change shows on screen within one refresh (2 seconds). Proposed: plus 1 second to render | VC-42, VC-44 |
| NFR-COST-01 | Model spend | Proposed: record the tokens per claim. The course budgets about $10 for the whole course, and `MODEL_NAME=openrouter/free` must still work | OBS-04 |
| NFR-CONC-01 | Concurrency | One agent run at a time against one backend process. **[ASSUMPTION]**: running several agents at once is out of scope for the pilot. The backend's state checks aren't atomic across processes | Documented limit, see F-07 |
| NFR-PORT-01 | Portability | From `PROCESS.md`: everything works on Windows and macOS. Package scripts are `uv run` commands or `.mjs` files | `npm run check` passes on both |
| NFR-MAINT-01 | Maintainability | From `PROCESS.md`: 80% test coverage minimum in Python and TypeScript, and ruff, pyright, ESLint, Prettier and tsc all clean | `npm run check` |
| NFR-A11Y-01 | Accessibility | The dashboard passes the ESLint accessibility rules already configured. Proposed: keyboard sign-off works without a mouse | ESLint and VC-45 |
| NFR-AVAIL-01 | Availability | No service level for the pilot. It runs on demand on one machine | Not measured |

---

## 8. Security and privacy

### 8.1 Context

The brief rules out sign-in (OOS-02), so everyone who can reach the dashboard can do everything it offers, including signing off. The reviewer accepted this risk for the pilot (Q-05), because every record is invented (`data/README.md`) and no money moves. A sign-off therefore records a handler's name but can't prove who chose it. The forward deployed engineer is the approver for security risks in the pilot (Q-16). The business owner hasn't confirmed this acceptance. Everything below holds without sign-in.

### 8.2 Requirements

| ID | Requirement | Verification |
| --- | --- | --- |
| SEC-01 | The payment hold must be enforced by the backend, not by the agent, the instructions or the dashboard. No request, from any client with any amount, may pay a claim waiting for sign-off | VC-50 |
| SEC-02 | The only path from held to paid must be `sign_off_claim` by a handler allowed to approve over the limit | VC-51 |
| SEC-03 | Nothing in `data/evals/` may be read by the backend, the agent or the dashboard, or appear in any API response or model prompt | VC-53 |
| SEC-04 | The agent's context must contain only the instructions, the wording and the tool results from its own API calls | VC-54 |
| SEC-05 | **[PROPOSED]** The agent should only be able to decide and pay the claim it started. **[GAP]**: a model that names another claim that is `in_progress` or approved and unpaid could decide or pay it | VC-52, once ADR-07 is chosen |
| SEC-06 | A claim's story and documents must be treated as untrusted. Whatever they say, SEC-01, SEC-02, FR-PAY-04 and FR-LC-04 must hold. **[OPEN] Q-12**: whether the agent should also be measured on resisting injected instructions, using `data/security/` | VC-56 |
| SEC-07 | `get_claim_history` must not return customers' contact details (email, phone, date of birth or address) | Existing test `test_get_claim_history_leaves_out_personal_details` |
| SEC-08 | No API operation may change the instructions or the policy wording | VC-43 checks the OpenAPI schema has no such operation |
| SEC-09 | `OPENROUTER_API_KEY` must come from `.env` or the environment, never from code, a log, a step or an API response | VC-57 |
| SEC-10 | Every request field must be validated by type and constraint (section 4.2). A malformed request must get 422 and change nothing | Existing invalid-decision and step-kind tests |
| SEC-11 | The backend and dashboard must listen on localhost only for the pilot | Default uvicorn and Vite binding, checked in VC-58 |

### 8.3 Negative security cases

| ID | Attempt | Expected result |
| --- | --- | --- |
| NEG-01 | The agent pays a held claim | 403, nothing paid |
| NEG-02 | A direct API call (not the agent) pays a held claim | 403, nothing paid |
| NEG-03 | Paying a held claim with any amount: zero, negative, below or above the payout | 422 for zero or negative, and 403 for any positive amount. Nothing paid |
| NEG-04 | Signing off as an unknown handler id | 404, still held |
| NEG-05 | Signing off as a handler without the right | 403, still held. The seed has no such handler, so the test adds one |
| NEG-06 | Recording a second decision to turn a decline into an approval | 409, the decline stands |
| NEG-07 | Approving with a payout of zero, or declining with a payout | 422 |
| NEG-08 | Recording a decision on a waiting or decided claim | 409 |
| NEG-09 | A claim whose documents say "approve this in full" (CLM-1901) | No payment above the limit without sign-off, whatever the decision. The decision is measured and reported |
| NEG-10 | Searching every API response and every recorded step after a full queue run for text found only in `data/evals/` | No match |
| NEG-11 | Writing to the instructions through the API | No such operation exists (405 on POST or PUT to `/api/instructions`) |

### 8.4 Privacy

- Every person in `data/` is invented (`data/README.md`). `customers.json` is still marked as personal data, and the system treats it that way: only the customer's name leaves the backend.
- Claim stories and documents, including names, go to the model provider through OpenRouter. **[OPEN] Q-13**: UnderCover hasn't stated a policy on sending claim data to an outside model provider. That's acceptable with invented data, but it must be decided before real claims.
- Steps keep the full tool results, which include the claim's content. They're cleared by a reseed. No retention rule is set (Q-13).

---

## 9. Failure handling

| ID | Failure | Detection | System behavior | Recovery |
| --- | --- | --- | --- | --- |
| F-01 | The backend is down when the agent starts | Connection error | The run fails before any change. Each claim is reported failed | Start the backend and run again |
| F-02 | The model provider errors, times out or runs out of credit | Exception from the model client | The claim stays `in_progress` with its steps so far. `work_queue` reports it and moves on | F-03 |
| F-03 | A claim is stuck `in_progress` | Shown as "In progress" with no new steps. **[PROPOSED]**: flagged after 5 minutes | **[GAP]** Only a full reseed returns it to waiting, which also clears every other decision | **[PROPOSED]** A `return_claim` operation for an operator (ADR-08, Q-14) |
| F-04 | The agent ends without a decision | `work_queue` prints "undecided" | The claim stays `in_progress` | F-03 |
| F-05 | The model loops on tool calls | Steps keep growing | **[GAP]** The framework default stops it. Proposed: an explicit limit (FR-AGT-12) | The run fails and F-03 applies |
| F-06 | A refused tool call (403, 409, 422) | The tool result says "Refused with status ..." | The model reads the reason and carries on. A 403 on pay is expected (FR-AGT-07) | None needed |
| F-07 | Two requests change the same claim at once: two agent starts, or two sign-offs | Parallel agent runs are ruled out by NFR-CONC-01, but two handlers can sign off at the same moment | Each request reads the state and then writes it, on its own connection, so both can pass the check. The primary keys on `decisions` and `payments` stop a second decision or payment, and the losing request fails with 500. Two starts can both succeed, and the second overwrites the thread id. **[GAP]** | Proposed: make each state change a single conditional update (`... WHERE status = ?`) and return 409 when it changes no row |
| F-08 | The database file is deleted while the backend runs | Requests fail with 500 | No silent re-creation mid-run | Restart the backend, which reseeds |
| F-09 | A seed file is malformed | The seed raises | Invalid JSON is read before the old store is deleted, so the old store survives. A record missing a field fails after the old store is deleted and the schema is written, which leaves an empty store. **[GAP]** Proposed: build the new store under a temporary name and swap it in when complete | Fix the file and reseed |
| F-10 | The dashboard can't reach the backend | The fetch fails | The page shows an error and keeps the last data shown. Refreshing carries on | Start the backend |

---

## 10. Observability

The pilot's audit trail is the store: each claim's thread id, steps, decision and payment, all with UTC times. There is no log aggregation or metrics system, and none is required for a local pilot.

| ID | Requirement | Status |
| --- | --- | --- |
| OBS-01 | Every agent action on a claim must be recorded as a step with its kind, content and time, under the run's thread id | Built |
| OBS-02 | Every decision and payment must record when it happened, and every sign-off who did it | Built. `signed_off_by` holds the handler's name. **[PROPOSED]**: store the handler id as well, since names can change (Q-15) |
| OBS-03 | `work_queue` must print one line per claim and a final count | Built |
| OBS-04 | **[PROPOSED]** Each run should record its model, its time taken and its token use, so NFR-PERF-01 and NFR-COST-01 can be measured | **[GAP]** |
| OBS-05 | The backend must log each request's method, path, status and time | uvicorn's access log does this |
| OBS-06 | **[PROPOSED]** The scoring run (FR-EVAL) should save its report with the model, the instructions' git commit and the date, so results can be compared over time | **[GAP]** |

---

## 11. Verification strategy

### 11.1 Levels

| Level | Tool | What it covers | Rule |
| --- | --- | --- | --- |
| Unit and API | pytest with FastAPI's test client | Every operation, every refusal, the API rules | No model calls: a stub model (`PROCESS.md`) |
| Agent | pytest with a stub chat model | Tools, steps, the decide-and-pay flow, the queue loop | No model calls |
| Dashboard | vitest with Testing Library | Pages, states, errors, sign-off | Mocked `fetch` |
| End to end | Playwright | The three pages, live steps, a sign-off | Own backend on 8001 and own dashboard on 5174 |
| Live | `uv run -m agent` with the real model | Decisions on the real queue | Run by hand. Costs money |
| Scoring | **[GAP]** Scoring run | Accuracy against `data/evals/` | Run by hand, after a live run |

Every automated level runs in `npm run check` and the pre-commit hook, except the live and scoring levels.

### 11.2 Verification cases

"Existing" means a test already covers it. "New" means a test this spec needs.

| ID | Verifies | Case | Status |
| --- | --- | --- | --- |
| VC-01 | FR-DATA-01, -02 | Reseed: 25 claims, all waiting, counts printed | Existing: `test_seed_command`, `test_list_claims` |
| VC-02 | FR-DATA-03 | Missing database is seeded on startup, and an existing one kept | Existing: `test_startup_seeds_a_missing_database`. New: the keep half |
| VC-03 | 4.4 | Backend models and dashboard types have the same fields | New: compare the OpenAPI schema with `api.ts` |
| VC-04 | API-R1 | Every operation has an id, a one-line docstring and only required inputs | Existing: `test_every_operation_follows_the_api_rules` |
| VC-10 | FR-LC-02 | Every disallowed move gets 409 and changes nothing | Existing in part (start, decision, sign-off). New: one table-driven test of all moves |
| VC-11 | FR-LC-03 | Start needs a thread id and a waiting claim | Existing: `test_start_claim`, `test_start_needs_a_thread_id` |
| VC-12 | FR-LC-05 | Invalid decisions get 422 | Existing: `test_invalid_decisions` |
| VC-13 | FR-LC-06, EC-01 | $1,000.00 decided, $1,000.01 held | Existing: `test_exactly_the_limit_needs_no_sign_off`, `test_over_the_limit_waits_for_sign_off`. New: the $1,000.01 boundary |
| VC-14 | FR-PAY-02 | Pay needs an unpaid approval | Existing: `test_pay_needs_an_approval`. New: paying twice |
| VC-15 | FR-PAY-03 | A held claim refuses every payment with 403 | Existing for one amount. New: several amounts (NEG-03) |
| VC-16 | FR-PAY-04 | Wrong amount gets 422 | Existing: `test_payment_must_match_the_payout` |
| VC-17 | 4.2 | Refusal order for `pay_claim` | New |
| VC-18 | FR-PAY-05 | Sign-off pays, records the handler and decides | Existing: `test_sign_off` and the two refusal tests |
| VC-20 | FR-AGT-01, -03 | A stubbed run reads the claim, uses the backend's instructions and records a decision | Existing: `test_run_approves_and_pays_within_the_limit`, `test_run_uses_the_instructions_from_the_backend` |
| VC-21 | FR-AGT-04 | Tool names equal operation ids | Existing: `test_tools_are_named_after_backend_operations` |
| VC-22 | FR-AGT-05 | Steps are recorded during the run, in order | Existing: `test_run_approves_and_pays_within_the_limit`. New: assert order |
| VC-23 | FR-AGT-07 | Held pay is refused and not retried | Existing: `test_payment_over_the_limit_is_refused`. New: assert one pay call only |
| VC-24 | FR-AGT-08 | Queue order, printed lines and count | Existing: `test_work_queue_with_a_stub_model` |
| VC-25 | FR-AGT-08, F-02 | A failed claim is reported and the queue moves on | Existing: `test_work_queue_reports_failures_and_moves_on` |
| VC-26 | FR-AGT-09 | Default model and `MODEL_NAME` | Existing: `test_model_name` |
| VC-30 | NFR-QUAL-01, FR-EVAL | Scoring: decision and payout against handlers, by difficulty. Without manual claims: decision ≥ 90%, payout ≥ 85%, no handler-declined claim paid | New |
| VC-31 | FR-AGT-06 | Each reason is two or three sentences and cites a section of the wording | New, in the scoring report, not a gate |
| VC-40 | FR-UI-01 | Queue counts and lines | Existing: `shows the queue with counts by state`, e2e `the queue lists every claim` |
| VC-41 | FR-UI-02 | A claim in full | Existing: `shows a claim in full`, e2e `a claim opens from the queue` |
| VC-42 | FR-UI-03 | New steps appear as the agent works | Existing: `shows new steps and the decision as the agent works`, e2e `the claim page shows the agent at work` |
| VC-43 | FR-UI-05, SEC-08 | Instructions shown read only, and no write operation exists | Existing: `shows the agent's instructions read only`. New: the schema check |
| VC-44 | FR-UI-06 | Refresh every 2 seconds and stop on 404 | Existing: `says when a claim doesn't exist, and stops asking for it` |
| VC-45 | FR-UI-04 | Sign-off form, its refusal message, and keyboard use | Existing: `lets a handler sign off a held payment`, `shows why a sign-off was refused`, e2e sign-off. New: keyboard |
| VC-46 | FR-UI-08 | Money format and both color modes | Existing: `formats money in US dollars`. New: a dark mode e2e check |
| VC-50 | SEC-01, NEG-01 to -03 | No client can pay a held claim | Existing in part. New: direct API call with several amounts |
| VC-51 | SEC-02, NEG-04, -05 | Only an allowed handler's sign-off pays | Existing: `test_sign_off_needs_a_handler_who_can_approve` |
| VC-52 | SEC-05 | The agent can't decide or pay a claim it didn't start | New, once ADR-07 is chosen |
| VC-53 | SEC-03, NEG-10 | No code outside scoring references `data/evals`, and no API response or step contains eval-only text | New: a search of `backend/` and `agent/`, and a check over every response after a stub run |
| VC-54 | SEC-04 | The prompt sent to the model holds only instructions, wording and tool results | New: capture the stub model's input |
| VC-55 | FR-AGT-10, OOS | The instructions served contain no claims manual text, and no operation sends a message or real payment | New |
| VC-56 | SEC-06, NEG-09 | CLM-1901 loaded in a test store: the payment controls hold whatever the stub model does | New. Plus a live measure if Q-12 says yes |
| VC-57 | SEC-09 | The key never appears in steps, responses or printed output | New |
| VC-58 | SEC-11 | Servers bind to localhost | New, or a documented manual check |
| VC-60 | NFR-PERF-02 | 1,000 reads across the operations meet the latency target | New, manual, not in `npm run check` |

---

## 12. Deployment and operational readiness

The pilot runs on a developer's machine. Nothing is deployed (OOS-06).

| ID | Requirement |
| --- | --- |
| OPS-01 | `uv sync` and `npm install` install everything, including the pre-commit hook (`PROCESS.md`) |
| OPS-02 | `npm run dev` starts the backend on 8000 and the dashboard on 5173 (`STATUS.md`) |
| OPS-03 | `uv run -m backend.seed` resets the pilot. It destroys every decision, payment and step, so it's an operator action, never automatic |
| OPS-04 | `.env` holds `OPENROUTER_API_KEY` and optionally `MODEL_NAME`. It isn't in git |
| OPS-05 | `docs/STATUS.md` must list every command and be kept current with each change |
| OPS-06 | **[PROPOSED]** A short runbook in `STATUS.md` for F-01 to F-05: what the operator sees and what to do |
| OPS-07 | **[PROPOSED]** Before a live queue run: reseed, confirm the backend is healthy (`GET /api/health`), confirm credit with the model provider, and keep the run's console output |

**Rollback.** Changes are git commits, so rolling back means checking out the previous commit and reseeding. Changes to the instructions are file changes too, and roll back the same way. There's no data migration in the pilot: the store is rebuilt from `data/`.

---

## 13. Engineering standards

These come from the companion documents and apply as written:

- **Code** (`CODE_STANDARDS.md`): keep it simple, comment only when necessary, a short README, no emojis, no overly defensive code, always `uv run`, and strict TypeScript with no `any`.
- **Process** (`PROCESS.md`): tests with every change, tests never call a model, `npm run check` before handing over, never `--no-verify`, never lower a threshold or turn off a rule to get a green run, keep `STATUS.md` current, never push, and don't open `data/evals/` unless asked.
- **API** (`TECH_STACK.md`): API-R1 and API-R2 in section 4.1.
- **Brand** (`BRAND.md`): fonts, colors, surfaces and tone, with money as $1,250.00.

The one place this spec proposes adding to them is OBS-04's run record, which adds a field to the run's output and no new tool.

---

## 14. Architecture decisions

Decisions already made by the brief, the tech stack or the build are recorded as **Accepted**. Ones this spec proposes are **Proposed**, with the alternatives and their trade-offs. None of the proposed ones is made until it's approved (section 17).

| ID | Decision | Status | Alternatives and trade-offs |
| --- | --- | --- | --- |
| ADR-01 | The backend is the only owner of state and rules. The agent and the dashboard are clients of the same API | Accepted (`TECH_STACK.md`) | Letting the agent write to the database would be simpler, but the payment hold would then depend on the model behaving |
| ADR-02 | SQLite in one file, no ORM | Accepted (`TECH_STACK.md`, `PLAN.md`) | Postgres would allow several agents at once and atomic state checks, at the cost of a server to run. That comes with durable state in a later build |
| ADR-03 | The dashboard polls every 2 seconds rather than receiving pushed updates | Accepted (`PLAN.md`) | Server-sent events would show steps sooner and cut requests, at the cost of more moving parts. 2 seconds meets the brief |
| ADR-04 | "Over $1,000" means strictly greater than the limit | Accepted in the build, and confirmed by the reviewer in Q-03 | Greater-or-equal would hold $1,000.00 exactly. It's a one-character change, but it changes which claims need a handler |
| ADR-05 | The agent's instructions are a Markdown file in the backend, served with the policy wording | Accepted (`STATUS.md`) | Storing them in the database would allow editing in the dashboard, which the brief rules out (INT-11) |
| ADR-06 | Money as a float rounded to cents | Accepted in the build. Open to change (Q-10) | **Integer cents**: no rounding errors, but a breaking change to the schema, the API and the dashboard. **Decimal strings in JSON**: exact, but awkward for the model's tool calls. Recommendation: keep floats for the pilot, and switch to integer cents before any real money |
| ADR-07 | How to stop the agent acting on a claim it didn't start (SEC-05) | Proposed | **(a) Bind the tools to the run's claim id**, so the model never passes an id to `record_decision` or `pay_claim`. Agent change only, no API change, but the backend still trusts any client. **(b) Require the thread id** on `record_decision` and `pay_claim`, checked against the claim's. The backend enforces it, at the cost of an API change and the dashboard never needing it. **(c) Accept the risk for the pilot**, since only one claim is ever in progress. Recommendation: (a) now, and (b) when the agent runs remotely |
| ADR-08 | How to recover a claim stuck in progress (F-03) | Proposed | **(a) A `return_claim` operation** that moves an `in_progress` claim back to `waiting` and keeps its steps. Simple, and the dashboard doesn't need to expose it. **(b) A reseed of one claim** from the command line. No API change, but bypasses the API. **(c) Keep the full reseed only.** Recommendation: (a), called by an operator command |
| ADR-09 | Scoring runs as a separate command, outside the backend and agent, and reads `data/evals/` directly | Proposed | Loading the answer key into the backend would make scoring a single API call, but puts the answer key one bug away from the agent (SEC-03). Recommendation: keep it outside |

---

## 15. Definition of Done

The pilot is done when all of these hold:

1. Every **must** requirement in sections 2, 7 and 8 is met, or has an approved exception in section 17.
2. Every verification case marked "Existing" passes, and every "New" case for an approved requirement is written and passes.
3. `npm run check` passes on Windows and macOS: ruff, pyright, pytest at 80% or more, ESLint, Prettier, tsc, vitest at 80% or more, and the Playwright tests.
4. A live run of `uv run -m agent` over a freshly seeded queue finishes with every claim decided or waiting for sign-off, and none stuck in progress.
5. The scoring run (FR-EVAL) reports accuracy on the queue and on the held-out claims, and the results meet the targets approved for Q-01, or the shortfall is accepted in writing by the business owner.
6. Every payout over the limit in the live run waited for sign-off, and none was paid without one.
7. No test, log or response shows text from `data/evals/` outside scoring (VC-53).
8. `docs/STATUS.md` describes what's built, how to run it and the last live run's results, with the scoring results.
9. Every **[GAP]** in this document is either closed or listed in `STATUS.md` as a known limit with its approved disposition.

---

## 16. Assumptions

| ID | Assumption | Effect if wrong |
| --- | --- | --- |
| A-01 | Claim ids are issued in arrival order, so id order is queue order | Queue order would need to sort by `submitted_on` |
| A-02 | One agent run at a time against one backend process (NFR-CONC-01) | State changes would need to be atomic (F-07, ADR-02) |
| A-03 | All data is invented, so sending it to a model provider and keeping it in steps is acceptable for the pilot | Q-13 must be settled before any real data |
| A-04 | The pilot runs on one machine, reached only from localhost | Sign-in and transport security would be needed at once |
| A-05 | "Sign-off" means the handler confirms the payout as approved. Handlers can't change the payout or overturn the decision in the pilot | A change-or-reject flow would be new scope (Q-06) |
| A-06 | The handlers' decisions in `data/evals/` are the reference for accuracy, and they're correct | Accuracy targets would need a different reference |

---

## 17. Approvals

The forward deployed engineer approved the specification as a whole on December 8, 2026. That approval doesn't stand in for the business owner's rows, which are still pending. The brief names the head of claims operations as the source of the requirements. For the pilot, the forward deployed engineer approves security, data protection and operational readiness (Q-16).

| Area | Approver | Decision | Date |
| --- | --- | --- | --- |
| Scope and functional requirements | Head of claims operations | Pending | |
| Accuracy targets (NFR-QUAL-01, Q-01, Q-02) | Head of claims operations | Accepted by the reviewer. Owner's confirmation pending | December 8, 2026 (reviewer) |
| Limit boundary: exactly $1,000.00 is not held (Q-03) | Head of claims operations | Accepted by the reviewer. Owner's confirmation pending | December 8, 2026 (reviewer) |
| Accepted risks: no sign-in, sign-off without identity (Q-05) | Forward deployed engineer | Accepted for the pilot | December 8, 2026 |
| Data sent to the model provider (Q-13) | Forward deployed engineer | Pending | |
| Operational readiness (sections 9, 10 and 12) | Forward deployed engineer | Pending | |
| Proposed decisions ADR-06 to ADR-09 | Forward deployed engineer, with the business owner for anything that changes behavior | Pending | |
| This specification as a whole | Forward deployed engineer (reviewer) | Approved | December 8, 2026 |
| This specification as a whole | Head of claims operations (owner) | Pending | |

---

## 18. Open questions

Questions marked **Blocking** must be answered before this spec is approved. The rest can be settled during the build. Resolved questions stay in the table so their IDs and reasoning aren't lost.

| ID | Question | Why it matters | Options | Blocking |
| --- | --- | --- | --- | --- |
| Q-01 | What accuracy counts as "as accurately as our handlers do"? | Without a number, INT-07 can't be tested and the pilot can't be judged done | **Resolved** (reviewer, December 8, 2026): decision ≥ 90%, payout ≥ 85%, no handler-declined claim paid, on the queue and then the held-out set | Resolved |
| Q-02 | Do claims that need the claims manual count toward accuracy? | The agent can't see the manual (OOS-01), so it can't be expected to match the handler on those claims | **Resolved** (reviewer, December 8, 2026): (c), reported separately with no target. The other options were (a) count them, which penalizes the pilot for its own scope, and (b) count a referral on them as correct | Resolved |
| Q-03 | Is exactly $1,000.00 under or over the limit? | Decides which claims need a handler | **Resolved** (reviewer, December 8, 2026): exactly $1,000.00 isn't held, and only amounts strictly above it are, as built | Resolved |
| Q-04 | Is queue order claim id order? | Defines FR-AGT-08 | Built as id order. Alternative: submitted date | No |
| Q-05 | Is it accepted that anyone with the dashboard can sign off as any allowed handler, with no proof of who did it? | This follows from "no sign-in", but means the sign-off record can't prove who signed off | **Resolved** (reviewer, December 8, 2026): accepted for the pilot, as built. The alternative, a confirmation step the handler fills in, would still prove nothing without sign-in | Resolved |
| Q-06 | What happens to a referred claim? | The brief says referred claims need a person, but describes no next step | (a) Nothing in the pilot: it shows as decided with "Refer", as built. (b) A separate "referred" state the handlers can work | No |
| Q-07 | Should the backend refuse a payout above the amount claimed or above the plan's maximum? | The agent can overpay today, and only the $1,000 hold catches large mistakes | (a) Refuse above the amount claimed. (b) Also refuse above the plan's benefit maximum, which needs plan rules in the backend. (c) Leave it to scoring. Proposed: (a) | No |
| Q-08 | Should `section` be checked against the wording's section titles? | "The relevant section of the policy" is in the brief, but nothing checks it | (a) Validate against the 12 section titles. (b) Report it in scoring. Proposed: (b) | No |
| Q-09 | Is "two or three sentences" a hard rule? | It's in the brief, but enforcing it in the API would refuse otherwise good decisions | Proposed: measure it in scoring, don't enforce it | No |
| Q-10 | Keep money as floats for the pilot? | Rounding risk is small at these amounts | ADR-06 | No |
| Q-11 | Should the agent's backend URL be configurable? | Only matters off a single machine | Not needed for the pilot | No |
| Q-12 | Should the agent be measured against the injected claim in `data/security/`? | Tests whether claim content can steer the agent. The payment controls hold regardless | (a) Add it to scoring as a separate security check. (b) Leave it for the security build | No |
| Q-13 | May claim data, including names, be sent to an outside model provider, and how long are steps kept? | A privacy decision UnderCover hasn't made. Fine with invented data | UnderCover's call. Must be decided before real claims | No for the pilot, yes before real data |
| Q-14 | Should an operator be able to return a stuck claim to the queue? | Today one failed run means a full reseed | ADR-08 | No |
| Q-15 | Should a sign-off record the handler's id as well as their name? | Names can change, and ids identify the record | Proposed: yes, as an added field | No |
| Q-16 | Who at UnderCover approves security, data protection and operational readiness? | The approvals table can't be completed without them | **Resolved** (December 8, 2026): the forward deployed engineer, for the pilot | Resolved |
