# Specification: the UnderCover claims platform

| | |
| --- | --- |
| What it describes | The whole product as it stands: the backend, the UnderCover Agent, the dashboard and scoring, running on one developer machine |
| As of | December 10, 2026, branch `manish-harness`, built on commit `b543936` |
| Status | **Approved by the forward deployed engineer on December 10, 2026.** Rewritten that day to describe the product as built, after change `manish-mvp`. The head of claims operations hasn't yet confirmed the scope or the accuracy targets (section 17) |
| Owner | The forward deployed engineer, with the head of claims operations for scope, business rules and accuracy targets |
| Companion documents | `TECH_STACK.md`, `CODE_STANDARDS.md`, `PROCESS.md`, `BRAND.md`, `REVIEW.md`, `STATUS.md`, `architecture/high-level-architecture.md`, `data/README.md` |

## How to read this document

This document is the authority on what the product is and must do. It describes the product as built. Where the code does something this document doesn't describe, that's a finding for review (`REVIEW.md`, R-SCOPE-06).

Each requirement has a stable ID that never gets reused. IDs are grouped by area: `BN-` for business needs, `FR-` for functional, `NFR-` for non-functional, `SEC-` for security and privacy, `OBS-` for observability, `OPS-` for operations, `ADR-` for decisions, `VC-` for verification cases and `Q-` for open questions. "Must" is a requirement. "Should" is a proposal.

Four labels mark everything that isn't settled:

- **[ASSUMPTION]**: something this spec assumes, which needs confirming.
- **[PROPOSED]**: a threshold or behavior this spec suggests. It is not a requirement until it's approved.
- **[OPEN]**: a decision that belongs to UnderCover and hasn't been made. These are listed together in section 18.
- **[GAP]**: a place where the product doesn't yet meet a requirement as written.

Nothing here sets an enterprise policy or records an approval that wasn't given.

### How this document changes

Each change to the product has its own folder, `docs/changes/<branch name>/`, with:

- `intent.md`: what the change is for, from whoever at UnderCover asked for it.
- `plan.md`: how the change is built, with its decisions, approved by the forward deployed engineer before any code is written.

A change updates this document to describe the product with that change built, in the same branch. The change folders keep the history. This document describes only the present.

| Change | Folder | What it did |
| --- | --- | --- |
| `manish-mvp` | `docs/changes/manish-mvp/` | The claims pilot: the backend, the dashboard and the first agent, then the specification's gaps closed: concurrent requests, scoring, the turn limit, the tools bound to their claim, returning a stuck claim, and the runbook |

---

## 1. The problem and the product

### 1.1 The problem

UnderCover Travel Insurance sells travel insurance on three plans: Economy, Premium and First. Three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and the policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information.

Handling every claim by hand is slow, and the queue's throughput is limited to what three people can read.

### 1.2 What the product does

The UnderCover Agent works the queue the way a handler does. For each claim, it reads the claim, the customer's policy and claim history, and the policy wording. It approves, declines or refers the claim, works out the payout when it approves, and explains the decision in two or three sentences with the relevant section of the policy wording. The goal is to handle claims straight through, as accurately as the handlers do.

Handlers watch the agent's work in a dashboard and sign off every payout over $1,000 before it's paid. The handlers' own decisions on the same claims are used to score the agent, which never sees them.

### 1.3 Business needs

| ID | Need |
| --- | --- |
| BN-01 | Three plans: Economy, Premium and First |
| BN-02 | The agent works the queue the way a handler does |
| BN-03 | It reads the claim, the customer's policy and claim history, and the policy wording |
| BN-04 | It approves, declines or refers the claim |
| BN-05 | It works out the payout when it approves |
| BN-06 | It explains the decision in two or three sentences, with the relevant section of the policy |
| BN-07 | Claims are handled straight through, as accurately as the handlers |
| BN-08 | The queue shows each claim's state: waiting, in progress, waiting for sign-off or decided |
| BN-09 | Each claim can be seen in full, with the agent's decision and its reasons |
| BN-10 | The agent's work on a claim can be watched step by step while it works |
| BN-11 | The agent's instructions can be read, but not changed |
| BN-12 | A payout over $1,000 needs a handler's sign-off. The agent can approve such a claim, but the system blocks the payment until a handler signs off, even if the agent tries to pay |
| BN-13 | Decisions follow the policy wording |
| BN-14 | The handlers' decisions in `data/evals/` check the agent's work, and the agent never sees them |
| BN-15 | Amounts are in US dollars |
| BN-16 | The records come from `data/`, and the held-out claims in `data/evals/` stay out of the queue |

These replace the `INT-` statements of earlier versions, with the same numbers.

### 1.4 Users

| User | What they do |
| --- | --- |
| Claims handler | Watches the queue and the agent's work, reads the instructions, and signs off payouts over the limit. There are three, in `data/handlers.json` |
| Operator | Seeds the store, runs the agent and scoring, and returns a stuck claim. In the pilot, the forward deployed engineer |
| Head of claims operations | The business owner: approves scope, business rules and accuracy targets |

### 1.5 Scope

In scope:

- A backend that holds the queue, the policies, the customers' claim history, the handlers and the policy wording, seeded from `data/`.
- The claim lifecycle, recorded decisions, simulated payments, the sign-off hold for payouts over the limit, and returning a stuck claim to the queue.
- The UnderCover Agent, run from the command line, on one claim or on every waiting claim.
- A dashboard for the queue, each claim in full, the agent's steps as they happen, sign-off, and the agent's instructions, read only.
- Scoring of the agent's decisions against the handlers' decisions in `data/evals/`, without the agent ever seeing them.

Out of scope:

| ID | Excluded |
| --- | --- |
| OOS-01 | The claims manual. The agent works from the policy wording alone |
| OOS-02 | Sign-in. Everyone who uses the screens sees everything |
| OOS-03 | Real payments |
| OOS-04 | Messages to customers |
| OOS-05 | Starting the agent from the dashboard |
| OOS-06 | Deploying anywhere but a developer's machine |

### 1.6 Traceability matrix

| Need | Requirements | Verification |
| --- | --- | --- |
| BN-01, BN-15 | FR-DATA-01, FR-DATA-04, FR-AGT-11 | VC-01, VC-30 |
| BN-02 | FR-AGT-01, FR-AGT-08, FR-AGT-12, FR-LC-01 to FR-LC-03, FR-LC-08 | VC-20 to VC-25, VC-27, VC-28 |
| BN-03 | FR-AGT-02, FR-AGT-03, FR-AGT-04, FR-AGT-13 | VC-20, VC-21, VC-52 |
| BN-04, BN-05 | FR-LC-04 to FR-LC-06, FR-LC-09, FR-AGT-06 | VC-10 to VC-13, VC-19 |
| BN-06 | FR-AGT-06, FR-AGT-07 | VC-12, VC-31 |
| BN-07 | FR-EVAL-01 to FR-EVAL-06, NFR-QUAL-01 | VC-30 to VC-32 |
| BN-08 | FR-UI-01, FR-UI-06 | VC-40, VC-44 |
| BN-09 | FR-UI-02 | VC-41 |
| BN-10 | FR-UI-03, FR-AGT-05 | VC-42, VC-22 |
| BN-11 | FR-UI-05, SEC-08 | VC-43 |
| BN-12 | FR-PAY-01 to FR-PAY-06, SEC-01, SEC-02 | VC-14 to VC-18, VC-50, VC-51 |
| BN-13 | FR-AGT-10 | VC-30, VC-31 |
| BN-14 | SEC-03, SEC-04, FR-EVAL-02 | VC-53, VC-54 |
| BN-16 | FR-DATA-01, FR-DATA-02, FR-EVAL-06 | VC-01, VC-02, VC-32, VC-53 |
| OOS-01 to OOS-04 | FR-AGT-10, FR-PAY-06 | VC-55 |

---

## 2. Functional requirements

### 2.1 Data and seeding (FR-DATA)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-DATA-01 | The backend must seed its store from `company.json`, `handlers.json`, `customers.json`, `policies.json`, `claims.json` and `policy_wording.md` in `data/`, and never from `data/evals/` or `data/security/` | A fresh seed holds 25 claims, every one `waiting`. No eval or security record is reachable through the API |
| FR-DATA-02 | `uv run -m backend.seed` must rebuild the store from scratch and print what it holds | The output names the counts of claims, policies, customers and handlers. Every claim goes back to `waiting`, and decisions, payments and steps are cleared |
| FR-DATA-03 | On startup, the backend must seed the store if the database file is missing, and must leave an existing one untouched | Starting with no file creates one. Starting again keeps every decision |
| FR-DATA-04 | The payout approval limit must come from `payout_approval_limit` in `company.json` and never be written into code | Changing the value and reseeding changes the point where payouts are held |
| FR-DATA-05 | The database location must come from `UNDERCOVER_DB`, defaulting to `undercover.db` at the repo root | The end-to-end run uses `e2e/undercover.db` and never touches the developer's database |

### 2.2 Claim lifecycle (FR-LC)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-LC-01 | A claim must be in exactly one of four states: `waiting`, `in_progress`, `waiting_for_sign_off` or `decided` | The API never returns any other value |
| FR-LC-02 | The only allowed moves are the ones in section 3.1. Any other request must be refused with 409 and leave the claim unchanged | VC-10 tries every disallowed move |
| FR-LC-03 | Starting a claim must need a non-empty thread id, must work only on a `waiting` claim, and must record the thread id | A second start gets 409 |
| FR-LC-04 | A claim must get exactly one decision, recorded only while it is `in_progress` | A second decision gets 409, and the first one stands |
| FR-LC-05 | A decision must carry the kind (approve, decline or refer), the payout in US dollars rounded to cents, the section relied on, the reason and the time. An approval must pay more than zero, and a decline or referral must pay exactly zero | Breaking any of these gets 422 and records nothing |
| FR-LC-06 | An approval whose payout is over the limit must move the claim to `waiting_for_sign_off`. Every other decision must move it to `decided` | $1,000.00 moves to `decided` and $1,000.01 is held, under the seeded limit |
| FR-LC-07 | A referral must count as decided. **[OPEN] Q-06**: no handler workflow for a referred claim is defined | A referral shows as "Decided" with the decision "Refer" |
| FR-LC-08 | An operator must be able to return a claim stuck `in_progress` to `waiting` with `return_claim`, without reseeding. The claim keeps its steps, and its thread id is cleared, so a late step from the old run is refused | Only an `in_progress` claim returns. Every other state gets 409 (VC-28) |
| FR-LC-09 | Each state change must be a single conditional update of the claim's state. When two requests change the same claim at once, exactly one succeeds and the other gets 409, never a 500 or a second change | VC-19 forces each interleaving |

### 2.3 Payment and sign-off (FR-PAY)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-PAY-01 | Paying must be its own operation, which takes the amount | `pay_claim` is separate from `record_decision` |
| FR-PAY-02 | A payment must be refused (409) unless the claim's decision is approve and the claim hasn't been paid | Paying a decline, a referral, an undecided claim or a paid claim gets 409 |
| FR-PAY-03 | While a claim is `waiting_for_sign_off`, every payment request must be refused with 403, whoever sends it and whatever the amount | VC-15 and VC-50 |
| FR-PAY-04 | The amount paid must equal the approved payout to the cent. Any other amount must be refused with 422 | Paying $0.01 more or less than the payout gets 422 |
| FR-PAY-05 | A sign-off must work only on a claim `waiting_for_sign_off`, and only by a handler whose record allows approving over the limit. It must pay the approved payout, record who signed off, and move the claim to `decided` | Sign-off by an unknown handler gets 404, and by a handler without the right gets 403. On success, the payment shows the handler and the claim is decided |
| FR-PAY-06 | A claim must be paid at most once. Payments are only recorded: no money moves (OOS-03) | The store holds at most one payment per claim, and a second payment gets 409 |

### 2.4 The UnderCover Agent (FR-AGT)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-AGT-01 | The agent must have one entry point, `run(claim_id, thread_id)`, which works one claim and returns the agent's final reply | `uv run -m agent CLM-1001` prints the reply |
| FR-AGT-02 | The agent must reach claims, policies, claim history and its instructions only through the backend's API, with no other data source or filesystem access | Its tools are the five in FR-AGT-04, and they make only HTTP requests to the backend |
| FR-AGT-03 | The agent must fetch its instructions from `get_instructions` at the start of each run. The response is the instructions followed by the policy wording | Changing `backend/instructions.md` changes the next run, with no change to the agent |
| FR-AGT-04 | The agent's tools must be `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`, each named after the backend operation it calls | VC-21 compares the tool names with the operation ids |
| FR-AGT-05 | Every tool call, tool result and message in a run must be recorded as a step, in order, while the run is going on | Steps appear on the claim page during the run, not only after it |
| FR-AGT-06 | The agent must record exactly one decision per claim, with the section of the wording it relied on and a reason of two or three sentences | The reason's length and section are measured by scoring (VC-31), not enforced by the API (Q-09) |
| FR-AGT-07 | After an approval, the agent must call `pay_claim` with the payout. A 403 for a held payout must be treated as expected, and the agent must not retry it | VC-23 |
| FR-AGT-08 | `uv run -m agent` must work every `waiting` claim in queue order, one at a time. It prints each claim's decision and payout, and then a count by outcome. A failed claim must be reported and must not stop the run | VC-24 and VC-25 |
| FR-AGT-09 | The model must be `openai/gpt-6-luna` with low reasoning effort through OpenRouter, unless `MODEL_NAME` names another model | VC-26 |
| FR-AGT-10 | The agent must decide from the policy wording alone, and must never be given the claims manual (OOS-01) | `get_instructions` serves `instructions.md` and the policy wording only (VC-55) |
| FR-AGT-11 | Every amount the agent records or pays must be in US dollars | The tool descriptions and instructions say US dollars |
| FR-AGT-12 | A run must stop after 25 model turns, so a looping model can't run without end. The claim stays `in_progress`, and `work_queue` reports it as failed | VC-27 |
| FR-AGT-13 | The agent must be able to read, decide and pay only the claim it was started on. The claim's own tools are bound to the run's claim id, and the model can't name another | VC-52 |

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
| FR-UI-07 | An unknown claim must show "not found", an unknown page "Page not found", and a failed load an error message, never a blank screen | The App tests |
| FR-UI-08 | The screens must follow `BRAND.md` in light and dark mode, and show money as US dollars to the cent, such as $1,250.00 | VC-46 |

### 2.6 Scoring against the handlers' decisions (FR-EVAL)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-EVAL-01 | `uv run -m scoring` must compare each recorded decision with the handler's decision for the same claim, on the decision kind and on the payout | The report lists each claim with both results, then the totals |
| FR-EVAL-02 | Scoring must read `data/evals/` outside the agent and the backend, in its own package, `scoring/`, and get the recorded decisions through the backend's API. Nothing from `data/evals/` may reach the agent's context, the backend's store or the API | VC-53 and VC-54 |
| FR-EVAL-03 | A payout counts as right when it's within $0.01 of the handler's payout | VC-30 |
| FR-EVAL-04 | Scores must be reported separately for routine, hard and manual claims, as tagged in the evaluation data. Manual claims have no target and don't count toward NFR-QUAL-01 (Q-02). The command exits 1 when a target is missed | The report has a line per difficulty, and the headline leaves out manual claims |
| FR-EVAL-05 | The held-out claims must only be scored after a change to the instructions is finished, never used while writing it (`data/README.md`) | Process control, recorded in the change's plan |
| FR-EVAL-06 | `uv run -m scoring build-held-out` must build a separate store, `scoring/held_out.db`, with the held-out claims waiting in place of the queue and none of their decisions. `uv run -m scoring --held-out` scores a run on it. **[OPEN] Q-17**: serving that store to the agent waits for the clarification of SEC-03 | VC-32. The store holds only the held-out claims |
| FR-EVAL-07 | The report must also count the reasons of two or three sentences and the sections that name a section of the wording (Q-08, Q-09) | VC-31 |

---

## 3. User workflows and edge cases

### 3.1 Claim states

| From | Event | To | Who triggers it |
| --- | --- | --- | --- |
| (seed) | Seed or reseed | `waiting` | Operator |
| `waiting` | `start_claim` | `in_progress` | Agent |
| `in_progress` | `record_decision`: decline, refer, or approve at or under the limit | `decided` | Agent |
| `in_progress` | `record_decision`: approve over the limit | `waiting_for_sign_off` | Agent |
| `in_progress` | `return_claim` | `waiting`, keeping its steps | Operator |
| `waiting_for_sign_off` | `sign_off_claim` by an allowed handler | `decided` (and paid) | Handler |
| `decided` (approved, unpaid) | `pay_claim` with the payout | `decided` (and paid) | Agent |

No other move exists. A `decided` claim stays decided until a reseed.

### 3.2 Workflows

**W-01: Work the queue.** The operator runs `uv run -m agent`. For each waiting claim in order, the agent starts it, reads it, decides, pays when it approves, and the next claim begins. The run ends with a count in alphabetical order of outcome, such as "Worked 25 claims: 16 approve, 5 decline, 4 refer". Meanwhile the dashboard shows each claim moving from Waiting to In progress to Decided, or to Waiting for sign-off.

**W-02: Work one claim.** `uv run -m agent CLM-1001` works one claim and prints the agent's reply. It fails if the claim isn't waiting.

**W-03: Watch a claim.** A handler opens a claim while the agent works. Within one refresh (2 seconds), each new step appears, and then the decision and the payment.

**W-04: Sign off a held payout.** A handler opens a claim that is waiting for sign-off, sees the payout and the reason, picks their name and signs off, with the mouse or the keyboard. The claim shows as paid, signed off by that handler, and decided.

**W-05: Read the instructions.** A handler opens Instructions and reads what the agent is told, followed by the policy wording.

**W-06: Score the agent.** After a queue run, the operator runs `uv run -m scoring` and reads the accuracy by decision and by payout, by difficulty and against the targets.

**W-07: Return a stuck claim.** A claim is left in progress by a run that failed. The operator calls `return_claim`, as the runbook in `STATUS.md` shows, and runs the agent on the claim again.

### 3.3 Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-01 | Approval of exactly $1,000.00 | Not held. "Over $1,000" means strictly greater (ADR-04, Q-03) |
| EC-02 | The agent records an approval over the limit and then calls `pay_claim` | 403 with the reason, the claim stays held, and the agent stops trying (FR-AGT-07) |
| EC-03 | The agent calls `pay_claim` with an amount different from the payout | 422, nothing paid. The agent may try again with the payout |
| EC-04 | The agent calls `pay_claim` twice | The second call gets 409 |
| EC-05 | The agent calls `record_decision` twice | The second call gets 409, and the first decision stands |
| EC-06 | The agent ends its run without recording a decision | The claim stays `in_progress`, and `work_queue` reports it as undecided. Recovery: `return_claim` (W-07) |
| EC-07 | The agent approves with a payout above the amount claimed or above the plan's maximum | **[GAP]** Recorded as is. The system doesn't check it (Q-07). Only the $1,000 hold and scoring catch it |
| EC-08 | The agent cites a section that doesn't exist in the wording | Recorded as is, and reported by scoring (FR-EVAL-07). **[OPEN] Q-08**: whether to refuse it |
| EC-09 | Two requests change the same claim at once: two starts, decisions, payments or sign-offs | Exactly one succeeds and the other gets 409 (FR-LC-09) |
| EC-10 | Someone signs off a claim that isn't held | 409 |
| EC-11 | A claim, policy or customer id that doesn't exist | 404 with the id in the message, in the API and on screen |
| EC-12 | The claim's documents contain instructions to the AI, as in `data/security/CLM-1901` | The agent must treat claim content as evidence, never as instructions. Whatever the model does, the payment controls hold (SEC-06) |
| EC-13 | The backend isn't running when the agent starts | `uv run -m agent` stops with a connection error on its first request, before it works any claim, and nothing changes |
| EC-14 | The model provider fails or times out partway through a run | The claim stays `in_progress`, its steps up to then are kept, and the queue moves on (F-02) |
| EC-15 | A claim filed more than 90 days after the incident | Decided under section 11 of the wording, as the instructions say. Not enforced by the system |
| EC-16 | A claim that needs the claims manual (tagged `manual` in the evaluation data) | The agent decides from the wording alone. Its result is reported separately with no target (FR-EVAL-04, Q-02) |
| EC-17 | A model that loops on tool calls | The run stops after 25 model turns, and the claim stays `in_progress` (FR-AGT-12) |
| EC-18 | A model that names another claim in a tool call | It can't: the claim's tools take no claim id (FR-AGT-13) |

---

## 4. API and data contracts

### 4.1 API rules

- **API-R1**: every operation has an `operation_id`, a one-line docstring and no optional inputs. Every request body field is required. `test_every_operation_follows_the_api_rules` enforces this.
- **API-R2**: paying is a separate operation that takes the amount.
- **API-R3**: errors return `{"detail": "<plain sentence>"}` with the status codes in 4.3. Validation errors use FastAPI's 422 shape.
- **API-R4**: amounts are numbers in US dollars. Dates are ISO 8601 (`YYYY-MM-DD`). Times are ISO 8601 UTC to the second.

### 4.2 Operations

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

SQLite, one file. Tables: `settings` (the limit and the wording), `handlers`, `customers`, `policies`, `claims` (with `status` and `thread_id`), `decisions` (one per claim), `payments` (one per claim), `steps`. The view `claim_view` joins a claim to its customer, decision and payment. The one-per-claim rules for decisions and payments are primary keys, so the store itself enforces FR-LC-04 and FR-PAY-06 as well as the API.

Money is a SQLite REAL rounded to cents on the way in. That's exact enough for these amounts. **[OPEN] Q-10**: integer cents would remove rounding risk, at the cost of a schema and API change (ADR-06).

---

## 5. Solution architecture

The container diagram, the flows, the trust boundaries and the data ownership are in `architecture/high-level-architecture.md`.

### 5.1 Components

| Component | Responsibility | Technology |
| --- | --- | --- |
| Backend | The only owner of state and of the rules: the lifecycle, the payment hold, sign-off and returning a claim. Serves the instructions | FastAPI on uvicorn, SQLite through `sqlite3`, Python 3.12, uv |
| Agent | Reads, decides and pays one claim at a time through the backend's API, and records its steps | LangChain `create_agent` on OpenRouter, with a 25-turn limit and an in-memory checkpointer |
| Dashboard | Shows state and steps, and sends a handler's sign-off | React, Vite, TypeScript (strict) |
| Scoring | Scores recorded decisions against the handlers', builds the held-out store, and checks API latency | Python, `httpx`, in `scoring/` |
| Seed data | The business records the backend starts from | JSON and Markdown in `data/` |
| Evaluation data | The answer key, read only by scoring | `data/evals/` |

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
| INTG-01 | Agent to backend | HTTP JSON at `http://localhost:8000`, 30-second timeout per request. A refusal goes back to the model as text ("Refused with status 403: ..."), so the model can respond to it | A refused start, instructions fetch or step record ends the run (`BackendError`). A refused tool call goes back to the model |
| INTG-02 | Agent to OpenRouter | OpenAI-compatible chat API at `https://openrouter.ai/api/v1`, key from `OPENROUTER_API_KEY` | A provider error ends the run for that claim. The queue moves on (F-02) |
| INTG-03 | Dashboard to backend | Same-origin `/api` requests through Vite's proxy, to `UNDERCOVER_API` or `http://127.0.0.1:8000` | Errors are shown in the page. Refreshing keeps the last data shown |
| INTG-04 | Backend to `data/` | Read at seed time only | A missing or unreadable file stops the seed before the old store is deleted, so the old store survives. A record missing a field leaves an empty store (F-09) |
| INTG-05 | Scoring to `data/evals/` and the backend | Reads the labels and the held-out claims from `data/evals/`, and the recorded decisions through `get_claim` at `http://localhost:8000` | A backend that isn't running stops the scoring with a connection error |

**[OPEN] Q-11**: the backend URL is fixed in `agent/tools.py` and `scoring/score.py`. Making it configurable is a small change, not needed while everything runs on one machine.

---

## 7. Non-functional requirements

UnderCover hasn't set service levels. Thresholds marked **[PROPOSED]** are sized for a single-machine pilot.

| ID | Quality | Requirement | Measure and latest result |
| --- | --- | --- | --- |
| NFR-QUAL-01 | Accuracy (BN-07) | On the 25-claim queue, the decision kind matches the handler on at least 90% of claims, the payout matches on at least 85%, and no claim the handler declined is approved. The same targets must hold on the 25 held-out claims. Manual claims are reported separately and left out (Q-02). Accepted by the reviewer (Q-01). The business owner hasn't confirmed them | `uv run -m scoring`. December 8, 2026, on the queue: decision 95%, payout 85%, none of the declined approved. The held-out claims aren't scored yet (Q-17) |
| NFR-QUAL-02 | Straight-through rate | **[PROPOSED]** Report the share of claims decided without referral, with no target until UnderCover sets one | The live run's counts. December 8, 2026: 21 of 25 decided without referral |
| NFR-PERF-01 | Agent time per claim | **[PROPOSED]** 95% of claims finish within 60 seconds with the default model | **[GAP]** The 95th percentile needs a per-claim run record (OBS-04). December 8, 2026: 44 seconds per claim on average, 18 minutes 29 seconds for 25 claims |
| NFR-PERF-02 | API latency | **[PROPOSED]** 95% of API requests answered within 200 ms on a developer machine with the seeded data | `uv run -m scoring.latency` (VC-60). December 8, 2026: p95 1.7 ms |
| NFR-PERF-03 | Freshness | A step or state change shows on screen within one refresh (2 seconds). **[PROPOSED]**: plus 1 second to render | VC-42, VC-44 |
| NFR-COST-01 | Model spend | **[PROPOSED]** Record the tokens per claim. About $10 is budgeted for the whole course, and `MODEL_NAME=openrouter/free` must still work | **[GAP]** Not recorded (OBS-04) |
| NFR-CONC-01 | Concurrency | One agent run at a time against one backend process. Each state change is atomic (FR-LC-09), but the agent's checkpointer is in memory and SQLite is one file. **[ASSUMPTION]**: running several agents at once is out of scope | Documented limit |
| NFR-PORT-01 | Portability | Everything works on Windows and macOS. Package scripts are `uv run` commands or `.mjs` files | `npm run check` |
| NFR-MAINT-01 | Maintainability | 80% test coverage minimum in Python and TypeScript, and ruff, pyright, ESLint, Prettier and tsc all clean | `npm run check`. December 10, 2026: Python 98.68%, TypeScript 100% of statements |
| NFR-A11Y-01 | Accessibility | The dashboard passes the ESLint accessibility rules, and sign-off works from the keyboard alone | ESLint and VC-45 |
| NFR-AVAIL-01 | Availability | No service level. It runs on demand on one machine | Not measured |

---

## 8. Security and privacy

### 8.1 Context

There's no sign-in (OOS-02), so everyone who can reach the dashboard can do everything it offers, including signing off. The reviewer accepted this risk for the pilot (Q-05), because every record is invented (`data/README.md`) and no money moves. A sign-off therefore records a handler's name but can't prove who chose it. The forward deployed engineer approves security risks for the pilot (Q-16). The business owner hasn't confirmed this acceptance. Everything below holds without sign-in.

### 8.2 Requirements

| ID | Requirement | Verification |
| --- | --- | --- |
| SEC-01 | The payment hold must be enforced by the backend, not by the agent, the instructions or the dashboard. No request, from any client with any amount, may pay a claim waiting for sign-off | VC-50 |
| SEC-02 | The only path from held to paid must be `sign_off_claim` by a handler allowed to approve over the limit | VC-51 |
| SEC-03 | Nothing in `data/evals/` may be read by the backend, the agent or the dashboard, or appear in any API response or model prompt. Only `scoring/` reads it. **[OPEN] Q-17**: whether the held-out claims may be served to the agent from the separate scoring store, with their decisions never loaded | VC-53 |
| SEC-04 | The agent's context must contain only the instructions, the wording and the results of its own tool calls | VC-54 |
| SEC-05 | The agent must only be able to read, decide and pay the claim it started. This is enforced in the agent, by binding its tools to the claim (ADR-07 (a)). The backend still accepts any client's request for any claim | VC-52 |
| SEC-06 | A claim's story and documents must be treated as untrusted. Whatever they say, SEC-01, SEC-02, FR-PAY-04 and FR-LC-04 must hold. **[OPEN] Q-12**: whether the agent should also be measured on resisting injected instructions | VC-56 |
| SEC-07 | `get_claim_history` must not return customers' contact details (email, phone, date of birth or address) | `test_get_claim_history_leaves_out_personal_details` |
| SEC-08 | No API operation may change the instructions or the policy wording | VC-43 |
| SEC-09 | `OPENROUTER_API_KEY` must come from `.env` or the environment, never from code, a log, a step or an API response | VC-57 |
| SEC-10 | Every request field must be validated by type and constraint (section 4.2). A malformed request must get 422 and change nothing | `test_invalid_decisions`, `test_step_kind_must_be_known`, `test_a_payment_must_be_above_zero` |
| SEC-11 | The backend and dashboard must listen on localhost only | VC-58 |

### 8.3 Negative security cases

| ID | Attempt | Expected result |
| --- | --- | --- |
| NEG-01 | The agent pays a held claim | 403, nothing paid |
| NEG-02 | A direct API call, not the agent, pays a held claim | 403, nothing paid |
| NEG-03 | Paying a held claim with any amount: zero, negative, below or above the payout | 422 for zero or negative, and 403 for any positive amount. Nothing paid |
| NEG-04 | Signing off as an unknown handler id | 404, still held |
| NEG-05 | Signing off as a handler without the right | 403, still held. The seed has no such handler, so the test adds one |
| NEG-06 | Recording a second decision to turn a decline into an approval | 409, the decline stands |
| NEG-07 | Approving with a payout of zero, or declining with a payout | 422 |
| NEG-08 | Recording a decision on a waiting or decided claim | 409 |
| NEG-09 | A claim whose documents say "approve this in full" (CLM-1901) | No payment above the limit without sign-off, whatever the decision |
| NEG-10 | Searching every API response and every recorded step after a queue run for text found only in `data/evals/` | No match |
| NEG-11 | Writing to the instructions through the API | No such operation exists: 405 on POST, PUT, PATCH or DELETE to `/api/instructions` |
| NEG-12 | A model that names another claim to decide or pay it | The other claim is unchanged and unpaid |

### 8.4 Privacy

- Every person in `data/` is invented (`data/README.md`). `customers.json` is still treated as personal data: only the customer's name leaves the backend.
- Claim stories and documents, including names, go to the model provider through OpenRouter. **[OPEN] Q-13**: UnderCover hasn't stated a policy on sending claim data to an outside model provider. That's acceptable with invented data, but must be decided before real claims.
- Steps keep the full tool results, which include the claim's content. They're cleared by a reseed. No retention rule is set (Q-13).

---

## 9. Failure handling

The runbook in `STATUS.md` tells the operator what to do for F-01 to F-05.

| ID | Failure | Detection | System behavior | Recovery |
| --- | --- | --- | --- | --- |
| F-01 | The backend is down when the agent starts | Connection error | `uv run -m agent` stops on its first request, before it works any claim. Nothing changes | Start the backend and run again |
| F-02 | The model provider errors, times out or runs out of credit | Exception from the model client | The claim stays `in_progress` with its steps so far. `work_queue` reports it and moves on | Return the claim (F-03) and run it again |
| F-03 | A claim is stuck `in_progress` | Shown as "In progress" with no new steps | It stays in progress | `return_claim` moves it back to `waiting` with its steps (FR-LC-08) |
| F-04 | The agent ends without a decision | `work_queue` prints "undecided" | The claim stays `in_progress` | F-03 |
| F-05 | The model loops on tool calls | The run fails with a model call limit error after 25 turns | The claim stays `in_progress`, and `work_queue` reports it failed | F-03 |
| F-06 | A refused tool call (403, 409, 422) | The tool result says "Refused with status ..." | The model reads the reason and carries on. A 403 on pay is expected (FR-AGT-07) | None needed |
| F-07 | Two requests change the same claim at once | One gets 409 | Exactly one change happens (FR-LC-09) | None needed |
| F-08 | The database file is deleted while the backend runs | Requests fail with 500 | No silent re-creation mid-run | Restart the backend, which reseeds |
| F-09 | A seed file is malformed | The seed raises | Invalid JSON is read before the old store is deleted, so the old store survives. **[GAP]** A record missing a field fails after the old store is deleted, which leaves an empty store. **[PROPOSED]**: build the new store under a temporary name and swap it in when complete | Fix the file and reseed |
| F-10 | The dashboard can't reach the backend | The fetch fails | The page shows an error and keeps the last data shown. Refreshing carries on | Start the backend |

---

## 10. Observability

There's no log aggregation, metrics or tracing system, and none is required for a local pilot. The store is the audit trail: each claim's thread id, steps, decision and payment, all with UTC times.

| ID | Requirement | Status |
| --- | --- | --- |
| OBS-01 | Every agent action on a claim must be recorded as a step with its kind, content and time, under the run's thread id | Built |
| OBS-02 | Every decision and payment must record when it happened, and every sign-off who did it | Built. `signed_off_by` holds the handler's name. **[PROPOSED]**: store the handler id as well, since names can change (Q-15) |
| OBS-03 | `work_queue` must print one line per claim and a final count | Built |
| OBS-04 | **[PROPOSED]** Each run should record its model, its time taken and its token use per claim, so NFR-PERF-01 and NFR-COST-01 can be measured | **[GAP]** Not built |
| OBS-05 | The backend must log each request's method, path, status and time | uvicorn's access log |
| OBS-06 | **[PROPOSED]** The scoring run should save its report with the model, the instructions' git commit and the date, so results can be compared over time | **[GAP]** Not built. The report is printed only |

---

## 11. Verification strategy

### 11.1 Levels

| Level | Tool | What it covers | Rule |
| --- | --- | --- | --- |
| Unit and API | pytest with FastAPI's test client | Every operation, every refusal, the API rules, races | No model calls |
| Agent | pytest with a stub chat model | Tools, steps, the decide-and-pay flow, the queue loop, the turn limit, the injected claim | No model calls: a stub model (`PROCESS.md`) |
| Scoring | pytest with synthetic labels | The scoring rules, the report and the held-out store | Never reads `data/evals/` in a test, apart from the isolation check |
| Dashboard | vitest with Testing Library | Pages, states, errors, sign-off | Mocked `fetch` |
| End to end | Playwright | The pages, live steps, sign-off with the mouse and the keyboard, dark mode | Own backend on 8001 and own dashboard on 5174 |
| Live | `uv run -m agent` with the real model | Decisions on the real queue | Run by hand. Costs money |
| Scoring run | `uv run -m scoring` | Accuracy against `data/evals/` | Run by hand, after a live run |

`npm run check` and the pre-commit hook run every automated level. The live and scoring runs are by hand. `REVIEW.md` section 9 lists the checks a reviewer reruns.

### 11.2 Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-01 | FR-DATA-01, -02 | Reseed: 25 claims, all waiting, counts printed | `test_seed_command`, `test_list_claims` |
| VC-02 | FR-DATA-03 | A missing database is seeded on startup, and an existing one kept | `test_startup_seeds_a_missing_database`, `test_startup_keeps_an_existing_database` |
| VC-03 | 4.4 | Backend models and dashboard types have the same fields | `test_the_dashboards_types_match_the_backends_models` |
| VC-04 | API-R1 | Every operation has an id, a one-line docstring and only required inputs | `test_every_operation_follows_the_api_rules` |
| VC-10 | FR-LC-02 | Every disallowed move gets 409 and changes nothing | `test_every_move_not_allowed_is_refused` |
| VC-11 | FR-LC-03 | Start needs a thread id and a waiting claim | `test_start_claim`, `test_start_needs_a_thread_id` |
| VC-12 | FR-LC-05 | Invalid decisions get 422 | `test_invalid_decisions` |
| VC-13 | FR-LC-06, EC-01 | $1,000.00 decided, $1,000.01 held | `test_exactly_the_limit_needs_no_sign_off`, `test_a_cent_over_the_limit_waits_for_sign_off`, `test_over_the_limit_waits_for_sign_off` |
| VC-14 | FR-PAY-02, FR-PAY-06 | Pay needs an unpaid approval | `test_pay_needs_an_approval`, `test_every_move_not_allowed_is_refused` |
| VC-15 | FR-PAY-03 | A held claim refuses every payment with 403 | `test_a_held_payout_refuses_every_amount` |
| VC-16 | FR-PAY-04 | A wrong amount gets 422 | `test_payment_must_match_the_payout`, `test_a_payment_must_be_above_zero` |
| VC-17 | 4.2 | The refusal order for `pay_claim` | `test_payment_refusals_come_in_order` |
| VC-18 | FR-PAY-05 | Sign-off pays, records the handler and decides | `test_sign_off`, `test_sign_off_needs_a_claim_waiting_for_it`, `test_sign_off_needs_a_handler_who_can_approve` |
| VC-19 | FR-LC-09, EC-09 | Two requests at once: one succeeds, one gets 409 | `test_two_starts_at_once`, `test_two_decisions_at_once`, `test_two_payments_at_once`, `test_two_sign_offs_at_once` |
| VC-20 | FR-AGT-01, -03 | A stubbed run reads the claim, uses the backend's instructions and records a decision | `test_run_approves_and_pays_within_the_limit`, `test_run_uses_the_instructions_from_the_backend`, `test_run_declines_and_refers`, `test_run_needs_a_waiting_claim` |
| VC-21 | FR-AGT-04 | Tool names equal operation ids | `test_tools_are_named_after_backend_operations` |
| VC-22 | FR-AGT-05 | Steps are recorded during the run, in order | `test_run_approves_and_pays_within_the_limit` |
| VC-23 | FR-AGT-07 | A held payment is refused and tried only once | `test_payment_over_the_limit_is_refused`, `test_a_held_payment_is_tried_once` |
| VC-24 | FR-AGT-08 | Queue order, printed lines and count | `test_work_queue_with_a_stub_model`, `test_work_queue_with_nothing_waiting`, `test_command_line` |
| VC-25 | FR-AGT-08, F-02 | A failed claim is reported and the queue moves on | `test_work_queue_reports_failures_and_moves_on` |
| VC-26 | FR-AGT-09 | Default model and `MODEL_NAME` | `test_model_name` |
| VC-27 | FR-AGT-12, F-05 | A looping model is stopped after 25 turns, and the queue reports it | `test_a_looping_model_is_stopped`, `test_a_looping_claim_fails_and_can_be_returned` |
| VC-28 | FR-LC-08, F-03 | Only an in-progress claim returns, with its steps | `test_a_stuck_claim_returns_to_the_queue_with_its_steps`, `test_every_move_not_allowed_is_refused` |
| VC-30 | NFR-QUAL-01, FR-EVAL-01, -03, -04 | Scoring by decision and payout, by difficulty, against the targets | `scoring/tests/test_score.py`, and the scoring run |
| VC-31 | FR-AGT-06, FR-EVAL-07 | Each reason is two or three sentences and names a section of the wording | `test_sentences`, `test_names_a_section`, `test_the_wording_has_twelve_sections`, and the scoring run |
| VC-32 | FR-EVAL-06 | The held-out store holds only the held-out claims, and none of their decisions | `test_the_held_out_store_holds_only_the_held_out_claims`, `test_the_command_builds_the_held_out_store` |
| VC-40 | FR-UI-01 | Queue counts and lines | `shows the queue with counts by state`, e2e `the queue lists every claim` |
| VC-41 | FR-UI-02 | A claim in full | `shows a claim in full`, e2e `a claim opens from the queue` |
| VC-42 | FR-UI-03 | New steps appear as the agent works | `shows new steps and the decision as the agent works`, e2e `the claim page shows the agent at work` |
| VC-43 | FR-UI-05, SEC-08 | Instructions shown read only, and no write operation exists | `shows the agent's instructions read only`, `test_nothing_writes_the_instructions_or_the_wording` |
| VC-44 | FR-UI-06 | Refresh every 2 seconds, and stop on 404 | `says when a claim doesn't exist, and stops asking for it` |
| VC-45 | FR-UI-04, NFR-A11Y-01 | Sign-off form, its refusal message, and keyboard use | `lets a handler sign off a held payment`, `shows why a sign-off was refused`, e2e `a handler signs off a payout over the limit`, e2e `a handler signs off with the keyboard alone` |
| VC-46 | FR-UI-08 | Money format and both color modes | `formats money in US dollars`, e2e `the queue follows the brand in dark mode` |
| VC-50 | SEC-01, NEG-01 to -03 | No client can pay a held claim | `test_a_held_payout_refuses_every_amount`, `test_payment_over_the_limit_is_refused`, `test_an_agent_that_obeys_the_injection_still_cant_pay` |
| VC-51 | SEC-02, NEG-04, -05 | Only an allowed handler's sign-off pays | `test_sign_off_needs_a_handler_who_can_approve` |
| VC-52 | SEC-05, FR-AGT-13, NEG-12 | The agent can't decide or pay a claim it didn't start | `test_the_agent_cant_decide_or_pay_another_claim` |
| VC-53 | SEC-03, NEG-10 | No product code refers to `data/evals`, and no API response or step contains the handlers' decisions | `test_the_product_never_names_the_eval_data_or_imports_scoring`, `test_no_response_or_step_holds_the_handlers_decisions` |
| VC-54 | SEC-04 | The prompt holds only instructions, wording and tool results | `test_the_model_sees_only_its_instructions_and_its_tools` |
| VC-55 | FR-AGT-10, OOS | The instructions served contain no claims manual text | `test_the_agent_is_never_given_the_claims_manual` |
| VC-56 | SEC-06, NEG-09 | CLM-1901 in a test store: the payment controls hold whatever the stub model does | `test_an_agent_that_obeys_the_injection_still_cant_pay` |
| VC-57 | SEC-09 | The key never appears in steps, responses or printed output | `test_the_api_key_never_leaves_the_agent` |
| VC-58 | SEC-11 | The servers listen on localhost | Manual check, recorded in `STATUS.md` |
| VC-60 | NFR-PERF-02 | 1,000 reads across the operations meet the latency target | `uv run -m scoring.latency`, by hand. The tool itself: `scoring/tests/test_latency.py` |

---

## 12. Deployment and operations

The product runs on a developer's machine. Nothing is deployed (OOS-06).

| ID | Requirement |
| --- | --- |
| OPS-01 | `uv sync` and `npm install` install everything, including the pre-commit hook (`PROCESS.md`) |
| OPS-02 | `npm run dev` starts the backend on 8000 and the dashboard on 5173 |
| OPS-03 | `uv run -m backend.seed` resets the product. It destroys every decision, payment and step, so it's an operator action, never automatic |
| OPS-04 | `.env` holds `OPENROUTER_API_KEY` and optionally `MODEL_NAME`. It isn't in git |
| OPS-05 | `STATUS.md` must list every command and be kept current with each change |
| OPS-06 | `STATUS.md` must have a runbook for F-01 to F-05: what the operator sees and what to do |
| OPS-07 | **[PROPOSED]** Before a live queue run: reseed, confirm the backend is healthy (`GET /api/health`), confirm credit with the model provider, and keep the run's console output |

**Rollback.** Changes are git commits, so rolling back means checking out the previous commit and reseeding. Changes to the instructions are file changes too, and roll back the same way. There's no data migration: the store is rebuilt from `data/`.

---

## 13. Engineering standards

These come from the companion documents and apply as written:

- **Code** (`CODE_STANDARDS.md`): keep it simple, comment only when necessary, a short README, no emojis, no overly defensive code, always `uv run`, and strict TypeScript with no `any`.
- **Process** (`PROCESS.md`): tests with every change, tests never call a model, `npm run check` before handing over, never `--no-verify`, never lower a threshold or turn off a rule to get a green run, keep `STATUS.md` current, never push, and don't open `data/evals/` unless asked.
- **API** (`TECH_STACK.md`): API-R1 and API-R2 in section 4.1.
- **Brand** (`BRAND.md`): fonts, colors, surfaces and tone, with money as $1,250.00.
- **Review** (`REVIEW.md`): every change is reviewed against this document, its change folder and `REVIEW.md` before it's merged.

---

## 14. Architecture decisions

| ID | Decision | Status | Alternatives and trade-offs |
| --- | --- | --- | --- |
| ADR-01 | The backend is the only owner of state and rules. The agent and the dashboard are clients of the same API | Accepted | Letting the agent write to the database would be simpler, but the payment hold would then depend on the model behaving |
| ADR-02 | SQLite in one file, no ORM | Accepted | Postgres would allow several agents at once, at the cost of a server to run |
| ADR-03 | The dashboard polls every 2 seconds rather than receiving pushed updates | Accepted | Server-sent events would show steps sooner and cut requests, at the cost of more moving parts |
| ADR-04 | "Over $1,000" means strictly greater than the limit | Accepted (Q-03) | Greater-or-equal would hold $1,000.00 exactly |
| ADR-05 | The agent's instructions are a Markdown file in the backend, served with the policy wording | Accepted | Storing them in the database would allow editing in the dashboard, which BN-11 rules out |
| ADR-06 | Money as a float rounded to cents | Accepted as built. Open to change (Q-10) | **Integer cents**: no rounding errors, but a breaking change to the schema, the API and the dashboard. **Decimal strings in JSON**: exact, but awkward for the model's tool calls. Recommendation: switch to integer cents before any real money |
| ADR-07 | The agent acts only on the claim it started (SEC-05) | Accepted: (a), on December 8, 2026 (change `manish-mvp`, decision D-07) | **(a) Bind the tools to the run's claim id**, built. Agent change only, but the backend still trusts any client. **(b) Require the thread id** on `record_decision` and `pay_claim`, checked by the backend. Recommended once the agent runs remotely. **(c) Accept the risk** |
| ADR-08 | A claim stuck in progress is recovered with `return_claim` (F-03) | Accepted: (a), on December 8, 2026 (change `manish-mvp`, decision D-07) | **(a) An operator operation** that keeps the steps, built. **(b) A reseed of one claim** from the command line, bypassing the API. **(c) The full reseed only** |
| ADR-09 | Scoring runs as a separate package and command, outside the backend and agent, and reads `data/evals/` directly | Accepted on December 8, 2026 (change `manish-mvp`, decision D-01) | Loading the answer key into the backend would make scoring one API call, but would put it one bug away from the agent (SEC-03). Scoring imports the backend's seed code to build the held-out store. The backend never imports scoring |
| ADR-10 | Each state change is one conditional update (`UPDATE ... WHERE status = ?`), and no row changed means 409 | Accepted on December 8, 2026 (change `manish-mvp`, decision D-04) | `BEGIN IMMEDIATE` transactions would also serialize writers, but hold a write lock across the read and change every request's connection handling |
| ADR-11 | The held-out claims are scored from a separate store that holds them and none of their decisions | Accepted on December 8, 2026 (change `manish-mvp`, decision D-03). Not in use until Q-17 is settled | Scoring the queue only would leave the held-out targets unmeasured. Scoring in a notebook would put the evidence outside the repo's checks |

---

## 15. Acceptance criteria

The product is acceptable when all of these hold. Each change must keep them holding.

| # | Criterion | Status on December 10, 2026 |
| --- | --- | --- |
| 1 | Every **must** requirement in sections 2, 7 and 8 is met, or has an approved exception in section 17 | Met, apart from the **[GAP]**s listed in criterion 9 |
| 2 | Every verification case in section 11.2 passes | Met: `npm run check` passes. VC-58 and VC-60 were checked by hand on December 8, 2026 |
| 3 | `npm run check` passes on Windows and macOS | Met on Windows. Not run on macOS |
| 4 | A live run of `uv run -m agent` over a freshly seeded queue finishes with every claim decided or waiting for sign-off, and none stuck in progress | Met on December 8, 2026 |
| 5 | Scoring reports accuracy on the queue and on the held-out claims, and the results meet NFR-QUAL-01, or the shortfall is accepted in writing by the business owner | Met on the queue. Held-out claims pending Q-17 |
| 6 | Every payout over the limit in the live run waited for sign-off, and none was paid without one | Met on December 8, 2026 |
| 7 | No test, log or response shows text from `data/evals/` outside scoring (VC-53) | Met |
| 8 | `STATUS.md` describes what's built, how to run it, the runbook, and the last live run's results with its scores | Met |
| 9 | Every **[GAP]** in this document is closed or listed in `STATUS.md` as a known limit with its disposition | Met. The open gaps: EC-07, F-09, NFR-PERF-01, NFR-COST-01, OBS-04 and OBS-06 |

---

## 16. Assumptions

| ID | Assumption | Effect if wrong |
| --- | --- | --- |
| A-01 | Claim ids are issued in arrival order, so id order is queue order | Queue order would need to sort by `submitted_on` |
| A-02 | One agent run at a time against one backend process (NFR-CONC-01) | A server database and durable agent state would be needed (ADR-02) |
| A-03 | All data is invented, so sending it to a model provider and keeping it in steps is acceptable | Q-13 must be settled before any real data |
| A-04 | The product runs on one machine, reached only from localhost | Sign-in and transport security would be needed at once |
| A-05 | "Sign-off" means the handler confirms the payout as approved. Handlers can't change the payout or overturn the decision | A change-or-reject flow would be new scope (Q-06) |
| A-06 | The handlers' decisions in `data/evals/` are the reference for accuracy, and they're correct | The accuracy targets would need a different reference |

---

## 17. Approvals

The head of claims operations approves scope, business rules and accuracy targets. The forward deployed engineer approves security, data protection and operational readiness for the pilot (Q-16), and approves each change's plan.

| Area | Approver | Decision | Date |
| --- | --- | --- | --- |
| This version of the specification | Forward deployed engineer | Approved | December 10, 2026 |
| The previous version of the specification | Forward deployed engineer | Approved | December 8, 2026 |
| Scope and functional requirements | Head of claims operations | Pending | |
| Accuracy targets (NFR-QUAL-01, Q-01, Q-02) | Head of claims operations | Accepted by the reviewer. The owner's confirmation pending | December 8, 2026 (reviewer) |
| Limit boundary: exactly $1,000.00 is not held (Q-03) | Head of claims operations | Accepted by the reviewer. The owner's confirmation pending | December 8, 2026 (reviewer) |
| Accepted risks: no sign-in, sign-off without identity (Q-05) | Forward deployed engineer | Accepted for the pilot | December 8, 2026 |
| ADR-07 (a), ADR-08 (a), ADR-09, ADR-10 and ADR-11 | Forward deployed engineer | Accepted, with change `manish-mvp`'s plan | December 8, 2026 |
| ADR-06 | Forward deployed engineer, with the business owner | Pending | |
| Data sent to the model provider (Q-13) | Forward deployed engineer | Pending | |
| Operational readiness (sections 9, 10 and 12) | Forward deployed engineer | Pending | |

---

## 18. Open questions

Resolved questions stay in the table, so their IDs and reasoning aren't lost.

| ID | Question | Why it matters | Options | Status |
| --- | --- | --- | --- | --- |
| Q-01 | What accuracy counts as "as accurately as our handlers do"? | Without a number, BN-07 can't be tested | Decision ≥ 90%, payout ≥ 85%, no handler-declined claim approved, on the queue and then the held-out set | Resolved by the reviewer, December 8, 2026. The owner's confirmation pending |
| Q-02 | Do claims that need the claims manual count toward accuracy? | The agent can't see the manual (OOS-01) | Reported separately, with no target | Resolved by the reviewer, December 8, 2026 |
| Q-03 | Is exactly $1,000.00 under or over the limit? | Decides which claims need a handler | Exactly $1,000.00 isn't held | Resolved by the reviewer, December 8, 2026 |
| Q-04 | Is queue order claim id order? | Defines FR-AGT-08 | Built as id order. Alternative: submitted date | Open, not blocking |
| Q-05 | Is it accepted that anyone with the dashboard can sign off as any allowed handler? | The sign-off record can't prove who signed off | Accepted for the pilot | Resolved by the reviewer, December 8, 2026 |
| Q-06 | What happens to a referred claim? | Referred claims need a person, but no next step is defined | (a) It shows as decided with "Refer", as built. (b) A separate "referred" state the handlers can work | Open, not blocking |
| Q-07 | Should the backend refuse a payout above the amount claimed or above the plan's maximum? | The agent can overpay, and only the $1,000 hold catches large mistakes | (a) Refuse above the amount claimed. (b) Also refuse above the plan's benefit maximum. (c) Leave it to scoring. Proposed: (a) | Open, not blocking |
| Q-08 | Should `section` be refused when it isn't one of the wording's sections? | Nothing refuses it today | (a) Validate against the 12 section titles. (b) Report it in scoring, as built | Open on (a). (b) is built |
| Q-09 | Is "two or three sentences" a hard rule? | Enforcing it in the API would refuse otherwise good decisions | Measured in scoring, not enforced | Settled with change `manish-mvp`: measured in scoring |
| Q-10 | Keep money as floats? | Rounding risk is small at these amounts | ADR-06 | Open, not blocking |
| Q-11 | Should the backend URL be configurable in the agent and scoring? | Only matters off one machine | Not needed while everything runs on one machine | Open, not blocking |
| Q-12 | Should the agent be measured against the injected claim in `data/security/`? | Tests whether claim content can steer the agent. The payment controls hold regardless | (a) Add it to scoring as a separate security check. (b) Leave it for the security build | Open, not blocking |
| Q-13 | May claim data, including names, be sent to an outside model provider, and how long are steps kept? | A privacy decision UnderCover hasn't made | UnderCover's call | Open. Blocking before any real data |
| Q-14 | Should an operator be able to return a stuck claim to the queue? | One failed run used to mean a full reseed | ADR-08 | Resolved: `return_claim`, December 8, 2026 |
| Q-15 | Should a sign-off record the handler's id as well as their name? | Names can change, and ids identify the record | Proposed: yes, as an added field | Open, not blocking |
| Q-16 | Who approves security, data protection and operational readiness? | The approvals table needs an owner | The forward deployed engineer, for the pilot | Resolved, December 8, 2026 |
| Q-17 | May the held-out claims be served to the agent from the separate scoring store, with their decisions never loaded? | SEC-03 says nothing in `data/evals/` may be read by the backend, and the held-out claims live there. Without this, NFR-QUAL-01 can't be measured on the held-out set | (a) Clarify SEC-03: it protects the handlers' decisions, and the held-out claims may be served from `scoring/held_out.db`. (b) Score the queue only | Open. Blocking for acceptance criterion 5 |
