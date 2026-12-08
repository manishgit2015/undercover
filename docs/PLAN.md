# Plan: closing the specification's gaps in the claims pilot

**STATUS: APPROVED BY THE ENGINEER ON DECEMBER 8, 2026, with the recommended answers to D-01 to D-07. Built: every phase is done except the held-out run, which waits for the engineer's SEC-03 clarification (D-03).**

| | |
| --- | --- |
| Inputs | `docs/intent.md` (the brief), `docs/SPEC.md` (approved by the forward deployed engineer on December 8, 2026), `AGENTS.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md`, `docs/STATUS.md`, the repository at commit `9fe8d4f` on `manish-agent-1` |
| Replaces | The pilot's build plan, all six phases done. It is in git history at `9fe8d4f:docs/PLAN.md` |
| Scope | Every **must** requirement in `docs/SPEC.md` that the build doesn't yet meet, plus the spec's missing verification cases. The spec's **[PROPOSED]** items are in phase 7, which runs only for the items the engineer approves one by one |
| Not in scope | Anything `docs/SPEC.md` lists as out of scope (OOS-01 to OOS-06), every open question it leaves unanswered (Q-04, Q-06 to Q-15), changes to the agent's instructions, and anything from a later build day |

## Contents

- Context: what exists and what's missing
- Decisions needed before implementation
- **1. Files That Change**
- **2. Order of Work**
- **3. Risks**
- **4. Proof**
- 5. Principal engineer review
- 6. Approval gate

---

## Context

### What the repository has (inspected, not assumed)

| Area | Inspected state |
| --- | --- |
| Backend | `backend/main.py` holds 13 FastAPI operations, with the state checks inline in each handler. `backend/database.py` holds the SQLite schema, the `claim_view` view and `seed()`. `backend/models.py` holds the Pydantic models. `backend/seed.py` is the seed command, and `backend/instructions.md` holds the agent's instructions |
| Agent | `agent/main.py`: `model()`, `call_backend()`, `steps()`, `run()` and `work_queue()`. `agent/tools.py`: the five `@tool` functions over `httpx`, with the backend at a fixed `http://localhost:8000` |
| Dashboard | React and Vite. `api.ts` has types written by hand to match the backend's models, `useLoad` polls every 2 seconds, and there are three pages and six components |
| Tests | 45 pytest tests (`backend/tests`, `agent/tests`), 23 vitest tests and 5 Playwright tests. Fixtures: a seeded database per test (`backend/tests/conftest.py`), the agent routed to a `TestClient` (`agent/tests/conftest.py`), and `StubModel`, which records prompts (`agent/tests/test_agent.py`). Helpers in `test_workflow.py`: `start`, `decide`, `pay`, `sign_off` |
| Quality gates | `npm run check` runs ruff format and lint, pyright, pytest with coverage of at least 80%, Prettier, ESLint, tsc, vitest with coverage of at least 80%, and Playwright. `lefthook.yml` runs the checks for the part that changed on every commit. **There is no CI pipeline**: no `.github/` or other CI configuration exists |
| Tool scope | `pyproject.toml` limits ruff, pytest, coverage and pyright to `backend` and `agent`, and leaves out `community_contributions`. The lefthook Python job only fires for `{backend,agent}/**/*.py` |
| Baseline | `npm run check` passed on December 8, 2026 at `9fe8d4f`: 45 pytest tests with 99.22% coverage, 23 vitest tests with 100% statement coverage, 5 Playwright tests, and every linter clean |
| Eval loader | `get_sample_data()` is defined in the notebooks only (for example `labs/week1day2.ipynb`). It reads `evals/decisions.json` or `evals/held_out_decisions.json` and keys them by `claim_id`, using a `tiny` flag |
| Seed records | `data/policies.json` holds 50 policies and `data/customers.json` 49 customers. The 25 queue claims use 25 policies and 24 customers. **Unverified**: that the other policies and customers belong to the held-out claims |
| Security claim | `data/security/` holds CLM-1901, with policy POL-2901, which isn't in `data/policies.json` |

### What's missing

From `docs/SPEC.md`, the **must** requirements the build doesn't meet:

1. **FR-EVAL-01 to FR-EVAL-04 and NFR-QUAL-01**: no scoring against the handlers' decisions exists, so nothing yet shows the agent meets the accepted accuracy targets.
2. **EC-09 and F-07**: two requests that change the same claim at once can both pass the state check. The loser gets a 500, which section 4.3 calls a defect. Two starts can both succeed.
3. **Verification cases marked "New"** for requirements already built: VC-02, VC-03, VC-10, VC-13, VC-14, VC-15, VC-17, VC-22, VC-23, VC-43, VC-45, VC-46, VC-50, VC-53 to VC-58 and VC-60.
4. **Definition of Done items 4 to 9**: a fresh live run, scoring results, and `docs/STATUS.md` brought up to date.

### Contradictions found

| ID | Between | Contradiction | Handling |
| --- | --- | --- | --- |
| C-01 | NFR-QUAL-01 and SEC-03, FR-DATA-01 | NFR-QUAL-01 requires the targets to hold on the 25 held-out claims. That needs the agent to decide them, through the backend. But SEC-03 says nothing in `data/evals/` may be read by the backend or appear in an API response, and the held-out claims live in `data/evals/` | **Blocking decision D-03.** This plan doesn't edit `docs/SPEC.md` |
| C-02 | `docs/PROCESS.md` and FR-EVAL | PROCESS says not to open `data/evals/` unless asked, but building and checking the scoring needs its exact field names | **Decision D-02** |
| C-03 | `docs/PROCESS.md` and this plan's phase 7 | PROCESS says to implement every phase without stopping. Phase 7 is gated item by item | Approvals for phase 7 are collected before implementation starts, so the build never has to stop mid-way |
| C-04 | `AGENTS.md` and this file | `AGENTS.md` describes `docs/PLAN.md` as "the plan for the pilot" | Task T6.3 updates that line. Approving this plan approves that edit |

---

## Decisions needed before implementation

The implementation can't start until D-01 to D-05 are answered. D-06 and D-07 can be answered with the approval.

| ID | Decision | Options and trade-offs | Recommendation | Blocks |
| --- | --- | --- | --- | --- |
| D-01 | Where the scoring code lives | **(a) A new top-level `scoring/` package.** Keeps the answer key outside the agent and the backend (FR-EVAL-02, ADR-09). It needs config changes to `pyproject.toml` and `lefthook.yml` so the checks cover it. **(b) Inside `agent/`.** No config change, but it puts the answer key one import away from the agent, which breaks FR-EVAL-02. **(c) Notebooks only.** No product code, but untested and outside `npm run check` | (a) | Phase 4 |
| D-02 | Permission to open `data/evals/` during implementation | Needed once to confirm the field names (T0.3), and by the scoring tests' eval-isolation check (T3.4). Without it, scoring is built against the field names in `data/README.md`, which are unverified | Grant it, for those two uses only | T0.3, phase 4 |
| D-03 | How the held-out claims are scored (C-01) | **(a) A separate scoring database.** A scoring command builds `scoring/held_out.db` from the normal seed and swaps in the held-out claims, but never the held-out decisions. The backend is then started on that file for the run. The agent sees held-out claims but never a decision. Needs a written clarification of SEC-03 and FR-DATA-01 in `docs/SPEC.md` (by you, since this plan doesn't edit the spec): the rule protects the handlers' decisions, and held-out claims may be served from a separate scoring database. **(b) Queue only.** No spec change, but Definition of Done item 5 can't be met. **(c) Score the held-out claims in a notebook.** Leaves the product untouched, but puts the evidence outside the repo's checks | (a), with the spec clarified first | T4.4, T6.1 |
| D-04 | How EC-09 and F-07 are fixed | **(a) Conditional updates.** Each state change becomes one `UPDATE ... WHERE claim_id = ? AND status = ?`, and a change of zero rows returns 409. Smallest change, no schema change, and the same pattern for every operation. **(b) `BEGIN IMMEDIATE` transactions**, which serialize writers. Also correct, but holds a write lock across the read and changes the connection handling for every request. **(c) Leave it**, which keeps a known 500 that section 4.3 calls a defect | (a) | Phase 2 |
| D-05 | Spending on live model runs | One queue run of 25 claims, plus 25 held-out claims if D-03 is (a), on `openai/gpt-6-luna`. The last queue run took 2 minutes 47 seconds. `MODEL_NAME=openrouter/free` costs nothing, but its scores wouldn't reflect the default model | Approve two runs on the default model | T6.1 |
| D-06 | What to do if the scores miss the targets | Changing `backend/instructions.md` to improve accuracy is a later build (IMPROVE), so it isn't in this plan. A shortfall is reported, and the head of claims operations accepts it or not (Definition of Done item 5) | Report the shortfall, with no change to the instructions | T6.2 |
| D-07 | Which phase 7 items to build | G-01 to G-07, each approved or declined on its own (section 2, phase 7) | Approve G-01, G-02, G-03 and G-07. Decide G-04 to G-06 on their merits | Phase 7 |

### Decisions as approved (December 8, 2026)

| ID | Answer |
| --- | --- |
| D-01 | (a): a new top-level `scoring/` package, with `pyproject.toml` and `lefthook.yml` widened to cover it |
| D-02 | Granted, for T0.3 and the eval-isolation test only |
| D-03 | (a): a separate scoring database with the held-out claims and never their decisions. The SEC-03 and FR-DATA-01 clarification goes into `docs/SPEC.md` by the engineer's hand. Until it's there, the held-out store may be built and tested but not served to the agent |
| D-04 | (a): conditional updates, with 409 when no row changes |
| D-05 | Two live runs on the default model: the queue and the held-out claims |
| D-06 | Report a shortfall. No change to the agent's instructions |
| D-07 | G-01, G-02, G-03 and G-07 approved. G-04, G-05 and G-06 not approved: they stay out of this build |

### T0.3 findings (December 8, 2026)

- `data/evals/decisions.json` and `held_out_decisions.json` each hold 25 records with the same fields: `claim_id`, `decision`, `payout`, `over_approval_limit`, `handler_id`, `decided_on`, `reason`, `reference`, `calculation`, `tests`, `difficulty`, `failure_class`, `needs`, `tone` and `tiny`.
- `difficulty` is one of `routine`, `hard` or `manual`. Each set has 5 `manual` claims.
- The queue's ids match `decisions.json` exactly, and the held-out claims' ids match `held_out_decisions.json`. The two sets share no ids.
- Every held-out claim's policy and customer is already in `data/policies.json` and `data/customers.json`, and the held-out claims have the same fields as the queue's.
- The fields that appear only in the eval files, for the isolation test: `calculation`, `difficulty`, `failure_class`, `needs`, `tone`, `tiny`, `over_approval_limit`, `decided_on`, `reference` and `tests`.

---

## 1. Files That Change

Paths marked **(new)** are proposed and don't exist yet. Every other path was inspected at `9fe8d4f`.

### 1.1 Application code

**`backend/main.py`: Modify (phase 2; phase 7 if G-03 is approved)**
- **Purpose:** fix the concurrent-change defect (EC-09, F-07).
- **Planned changes:** `start_claim`, `record_decision` and `sign_off_claim` change state with one conditional update and return 409 when it changes no row. `pay_claim` and `sign_off_claim` turn a duplicate-payment primary-key violation into 409. The messages and status codes stay those of section 4.2 of the spec. If G-03 is approved, it adds `return_claim`.
- **Requirements:** EC-09, F-07, FR-LC-02, FR-LC-04, FR-PAY-06, section 4.3. FR-LC-08 if G-03 is approved.
- **Dependencies:** `backend/database.py` (schema and primary keys), `backend/models.py`.
- **Architecture:** the backend stays the only owner of the rules (AP-1). No new layer, no ORM, and the handlers stay thin (AP-5, `CODE_STANDARDS.md`). The public API doesn't change.
- **Extensibility:** one conditional-update pattern for every state change, so later states (such as a referral workflow, Q-06) add one guarded update each. The same pattern carries over to Postgres in the later durable-state build.
- **Risks:** R-01, R-02, R-05.
- **Verification:** VC-10, the race tests in T2.1, and the existing workflow tests.

**`backend/database.py`: Reuse (phase 7 only if G-04 is approved)**
- No change unless G-04 is approved, in which case the store is built under a temporary name and swapped in.
- **Requirements:** F-09.
- **Risks:** R-03.
- **Verification:** G-04's seed test.

**`backend/models.py`, `backend/seed.py`, `backend/instructions.md`: Reuse, no change**
- `instructions.md` must not change in this plan (D-06).

**`agent/main.py`, `agent/tools.py`: Reuse (phase 7 only if G-01, G-02 or G-05 is approved)**
- **Planned changes:** G-01 sets a turn limit on `create_agent`'s run. G-02 builds the tools for one claim id, so the model never passes one. G-05 records the model, the time taken and the token use per run.
- **Requirements:** FR-AGT-12, FR-AGT-13, SEC-05, OBS-04.
- **Architecture:** tool names stay those of the backend's operations (FR-AGT-04), and the agent reaches data only through the API (AP-2).
- **Extensibility:** G-02 builds the tools per claim with a factory, which is also where a later harness build adds middleware.
- **Risks:** R-06, R-07.
- **Verification:** VC-21, VC-52 and the G-01, G-02 and G-05 tests.

**`scoring/__init__.py`, `scoring/__main__.py`, `scoring/score.py` (new): Create (phase 4)**
- **Purpose:** FR-EVAL. Kept outside `backend/` and `agent/` (D-01, ADR-09).
- **Planned changes:**
  - `uv run -m scoring` reads the recorded decisions from `GET /api/claims` and the handlers' decisions from `data/evals/decisions.json`.
  - It prints one line per claim (decision right or wrong, payout right or wrong) and totals by difficulty. The headline figures leave out `manual` claims.
  - It prints the reason checks (two or three sentences, and a section that names one of the wording's 12 sections) without gating on them.
  - It exits nonzero when a headline target is missed.
  - `--held-out` scores against `data/evals/held_out_decisions.json` (D-03).
  - A function that builds the held-out scoring database (D-03 option (a) only).
- **Requirements:** FR-EVAL-01 to FR-EVAL-05, NFR-QUAL-01, NFR-QUAL-02, Q-01, Q-02, VC-30, VC-31.
- **Dependencies:** the backend's API (read only), `data/evals/` (read only), `backend.database.seed` (D-03 (a) only, to build the scoring database).
- **Architecture:** never imported by `backend/` or `agent/` (VC-53). It reads decisions only through the API. It has no model calls.
- **Extensibility:** scoring takes a list of recorded decisions and a mapping of labels, so the later swarm build's evaluations, a second label set or a new difficulty need no change to the comparison itself.
- **Risks:** R-08, R-09, R-10, R-11.
- **Verification:** T4 tests, and VC-53.

**`scoring/latency.py` (new): Create (phase 5)**
- **Purpose:** VC-60, a manual latency check.
- **Planned changes:** `uv run -m scoring.latency` sends 1,000 reads across the read operations to a running backend and prints the p50 and p95 times.
- **Requirements:** NFR-PERF-02.
- **Risks:** R-12.
- **Verification:** its own output, recorded in `docs/STATUS.md`. It isn't part of `npm run check`.

### 1.2 Test code

| File | Action | Planned changes | Requirements | Phase |
| --- | --- | --- | --- | --- |
| `backend/tests/test_workflow.py` | Modify | A table-driven test of every disallowed move (VC-10). The $1,000.01 boundary (VC-13). Paying twice (VC-14). A held claim refusing several amounts, including a direct API call (VC-15, VC-50, NEG-03). The refusal order for `pay_claim` (VC-17). Race tests that fail before phase 2 and pass after (T2.1) | FR-LC-02, FR-LC-06, FR-PAY-02 to -04, SEC-01, EC-09 | 1, 2 |
| `backend/tests/test_claims.py` | Modify | Restarting keeps an existing store (VC-02) | FR-DATA-03 | 1 |
| `backend/tests/test_openapi.py` | Modify | No operation writes the instructions or the wording, and POST or PUT to `/api/instructions` gets 405 (VC-43, NEG-11) | SEC-08 | 1 |
| `backend/tests/test_contracts.py` (new) | Create | Compare each OpenAPI schema's fields with the matching interface in `dashboard/src/api.ts` (VC-03). Parse the TypeScript with the standard library, with no new dependency | Section 4.4 | 1 |
| `backend/tests/test_security.py` (new) | Create | No source file in `backend/` or `agent/` names `data/evals` (VC-53, static). After a stubbed queue run, no response or step holds an eval-only field name, or a handler's reason if D-02 allows (VC-53, runtime). The served instructions hold no claims manual text (VC-55) | SEC-03, FR-AGT-10 | 3 |
| `agent/tests/test_agent.py` | Modify | Steps are recorded in order (VC-22). Exactly one pay call after a 403 (VC-23). The stub model's prompts hold only the instructions, the wording and tool results (VC-54). The API key never appears in steps, responses or printed output (VC-57) | FR-AGT-05, FR-AGT-07, SEC-04, SEC-09 | 3 |
| `agent/tests/test_security.py` (new) | Create | Load CLM-1901, its policy and its customer from `data/security/` into the test database. A stub model that obeys the injected instruction (approving in full and paying) is still held at 403, and a direct `pay_claim` is still refused (VC-56) | SEC-06, NEG-09 | 3 |
| `scoring/tests/conftest.py`, `scoring/tests/test_score.py` (new) | Create | Synthetic labels and decisions, never the real `data/evals/`. Cases: an exact match, a wrong decision, payouts out by a cent and by more, a manual claim left out of the headline, an exit code for missed targets, the reason checks, and an unscored claim | FR-EVAL-01 to -04 | 4 |
| `e2e/agent.spec.ts` | Modify | Sign-off with the keyboard alone (VC-45) | NFR-A11Y-01, FR-UI-04 | 5 |
| `e2e/pages.spec.ts` | Modify | The queue in dark mode, through Playwright's `colorScheme`, checks the page background against `BRAND.md` (VC-46) | FR-UI-08 | 5 |

### 1.3 Configuration (called out separately)

**`pyproject.toml`: Modify (phase 4, D-01)**
- Add `scoring` to ruff's `include`, pytest's `testpaths`, coverage's `source` and pyright's `include`.
- No other change. No dependency is added, and no threshold or rule is lowered.
- **Risk:** R-13.

**`lefthook.yml`: Modify (phase 4)**
- Widen the Python job's glob to `{backend,agent,scoring}/**/*.py`.

### 1.4 API, schema and infrastructure (called out separately)

- **API:** no change to any existing operation's path, request or success response. Phase 2 turns one failure mode from 500 into 409, which matches section 4.3 of the spec. G-03 adds one operation, `return_claim`, only if it's approved.
- **Database schema:** no change. G-04 changes how the file is built, not the schema.
- **Infrastructure and deployment:** none. Nothing is deployed (OOS-06).
- **Dependencies:** none added or changed. Every test uses libraries already in `uv.lock` and `package-lock.json`.

### 1.5 Documentation

| File | Action | Planned changes | Phase |
| --- | --- | --- | --- |
| `docs/PLAN.md` | Modify | Tick the exit criteria as each task is done (`PROCESS.md`) | Every phase |
| `docs/STATUS.md` | Modify | The scoring and latency commands, the last live run, the scores, the race fix and the known limits (Definition of Done items 8 and 9) | 4, 5, 6 |
| `AGENTS.md` | Modify | Describe `docs/PLAN.md` as the current plan, not "the plan for the pilot" (C-04) | 6 |

### 1.6 Files that must not change

- `docs/SPEC.md` and `docs/intent.md`. A spec change, such as D-03's clarification, is the engineer's to make.
- Everything under `data/`, including `data/evals/` and `data/security/`.
- `backend/instructions.md` (D-06).
- `labs/`, `guides/`, `setup/`, `community_contributions/`.
- `package.json`, `package-lock.json`, `uv.lock`, `.python-version`.
- The dashboard's source under `dashboard/src/`. No phase needs it. If a test reveals a defect there, stop and ask.

### 1.7 Shared files and conflict points

`docs/PLAN.md`, `docs/STATUS.md`, `pyproject.toml` and `backend/tests/test_workflow.py` are touched by more than one task. Only the task that owns a phase changes them during that phase. With parallel lanes (section 2.9), only the aggregating agent changes `docs/PLAN.md` and `docs/STATUS.md`.

---

## 2. Order of Work

Each phase leaves `npm run check` green and is committed before the next one starts (`PROCESS.md`). The pre-commit hook runs the checks. Never use `--no-verify`, and never push.

Every task lists what it must prove and what it must not touch. How it's coded is the implementer's choice within those limits.

### Phase 0: Prerequisites

**T0.1: Confirm the baseline**
- **Objective:** start from a known green state.
- **Requirements:** NFR-MAINT-01.
- **Dependencies:** none.
- **Files:** none.
- **Instructions:** run `npm run check` on a clean tree, and record the counts and coverage.
- **Constraints:** if anything fails, stop. Don't fix unrelated failures inside this plan.
- **Extensibility:** not applicable.
- **Verification:** `npm run check`, which must exit 0.
- **Expected evidence:** the pytest, vitest and Playwright counts and the coverage figures.
- **Exit criteria:**
  - [x] Green, with 45 pytest, 23 vitest and 5 Playwright tests, or the counts at the start commit.
- **Escalation:** the baseline is red.

**T0.2: Record the approved decisions**
- **Objective:** make sure no task starts on an unmade decision.
- **Requirements:** D-01 to D-07.
- **Dependencies:** the engineer's approval.
- **Files:** `docs/PLAN.md`.
- **Instructions:** write each decision and the date into the decisions table, and remove the phase 7 items that weren't approved.
- **Constraints:** don't guess a missing answer.
- **Extensibility:** not applicable.
- **Verification:** read back the table.
- **Expected evidence:** a commit of `docs/PLAN.md`.
- **Exit criteria:**
  - [x] D-01 to D-05 answered.
  - [ ] D-03's spec clarification is in `docs/SPEC.md`, if D-03 is (a). Pending the engineer: held-out serving waits for it.
- **Escalation:** any of D-01 to D-05 unanswered.

**T0.3: Confirm the eval data's fields (only if D-02 is granted)**
- **Objective:** build scoring against real field names.
- **Requirements:** FR-EVAL-01, FR-EVAL-04.
- **Dependencies:** D-02.
- **Files:** none. Read only.
- **Instructions:** read the field names and value types in `data/evals/decisions.json` and `held_out_decisions.json`. Confirm the difficulty values (`routine`, `hard`, `manual`) and how the payout is held. Confirm that every held-out claim's policy and customer exist in `data/policies.json` and `data/customers.json`.
- **Constraints:** read field names, value types and ids only. Don't copy any reasons or decisions into code, tests, docs or the conversation.
- **Extensibility:** not applicable.
- **Verification:** a written note of the fields in the T4.1 commit message.
- **Expected evidence:** that note.
- **Exit criteria:**
  - [x] Field names confirmed.
  - [x] Held-out policies and customers present, or the gap reported.
- **Escalation:** the fields differ from `data/README.md`, or held-out policies are missing (which changes D-03).

### Phase 1: Contract tests for what's already built

These tests describe existing behavior, so they pass without code changes. If one fails, it has found a defect: stop and report it rather than change the code in this phase.

**T1.1: Lifecycle and payment tests**
- **Objective:** pin every state move and payment refusal.
- **Requirements:** FR-LC-02, FR-LC-06, FR-PAY-02 to FR-PAY-04, SEC-01, NEG-01 to NEG-03, NEG-06 to NEG-08.
- **Dependencies:** T0.1.
- **Files:** `backend/tests/test_workflow.py`.
- **Instructions:**
  - One table-driven test, using the existing helpers: for each state, every operation that isn't allowed from it gets 409, and the claim's state, decision and payment are unchanged.
  - Add $1,000.01, which is held.
  - Paying twice gets 409.
  - A held claim refuses amounts of 0.01, the payout and the payout plus 1, with 403. Zero and negative amounts get 422.
  - `pay_claim`'s refusal order, per section 4.2 of the spec.
- **Constraints:** test through the HTTP API only, and use no private functions.
- **Extensibility:** the table makes a later state one row.
- **Verification:** `uv run -m pytest backend/tests/test_workflow.py -q`.
- **Expected evidence:** the new tests pass with no change to application code.
- **Exit criteria:**
  - [x] VC-10, VC-13, VC-14, VC-15, VC-17 and VC-50 pass. VC-14 was already covered by `test_approve_and_pay_within_the_limit`.
- **Escalation:** any test reveals behavior other than section 4.2's.

**T1.2: Startup, instructions and contract tests**
- **Objective:** pin startup, read-only instructions and the dashboard's types.
- **Requirements:** FR-DATA-03, SEC-08, NEG-11, section 4.4.
- **Dependencies:** T0.1.
- **Files:** `backend/tests/test_claims.py`, `backend/tests/test_openapi.py`, `backend/tests/test_contracts.py` (new).
- **Instructions:**
  - Startup with an existing store keeps a recorded decision.
  - No path in the OpenAPI schema writes the instructions, and POST or PUT to `/api/instructions` gets 405.
  - For each model the dashboard uses, the set of field names in the OpenAPI schema equals the set in `api.ts`.
- **Constraints:** no new dependency. If parsing `api.ts` turns out fragile, stop and propose an alternative rather than add a library.
- **Extensibility:** the contract test catches drift when a later build adds a field.
- **Verification:** `uv run -m pytest backend/tests -q`.
- **Expected evidence:** the tests pass.
- **Exit criteria:**
  - [x] VC-02, VC-03 and VC-43 pass.
  - [x] Phase 1 committed.
- **Escalation:** a mismatch between `models.py` and `api.ts`.

### Phase 2: Fix concurrent state changes

**T2.1: Conditional state changes (D-04)**
- **Objective:** a lost race gets 409, never 500, and never a second start.
- **Requirements:** EC-09, F-07, FR-LC-03, FR-LC-04, FR-PAY-06, section 4.3.
- **Dependencies:** T1.1, D-04.
- **Files:** `backend/main.py`, `backend/tests/test_workflow.py`.
- **Instructions:**
  1. Write the failing tests first: two sign-offs of one held claim (one 200 and one 409, with one payment); two starts of one waiting claim (one 200 and one 409, and the first thread id kept); two decisions; and two payments. Force the interleaving deterministically (for example with threads and a barrier, or by changing the state between the check and the write). Don't rely on timing.
  2. Change each state-changing operation as D-04 decides. Keep every existing message and status code.
- **Constraints:**
  - No change to the API's shapes, the schema or the connection handling beyond what D-04 needs.
  - No broad refactor of `main.py`.
  - No overly defensive code (`CODE_STANDARDS.md` rule 4).
- **Extensibility:** the same guarded-update pattern for every state, as section 1.1 describes.
- **Verification:** `uv run -m pytest backend -q`, then `npm run check`.
- **Expected evidence:** the new tests fail before the change and pass after it, and every existing test passes.
- **Exit criteria:**
  - [x] Race tests pass. They failed first: two starts both got 200, and the losing decision, payment and sign-off each got 500.
  - [x] No 500 in any test.
  - [x] `npm run check` green: 84 pytest, 23 vitest, 5 Playwright.
  - [x] Committed.
- **Escalation:** the fix needs a schema or API change, or the tests can't be made deterministic.

### Phase 3: Agent and security tests

**T3.1: Agent behavior tests**
- **Objective:** pin the order of steps and the single pay call.
- **Requirements:** FR-AGT-05, FR-AGT-07.
- **Dependencies:** T0.1.
- **Files:** `agent/tests/test_agent.py`.
- **Instructions:** reuse `StubModel` and `script()`. Assert the recorded steps' kinds and order against the stub's script. Assert that after a 403 on pay, no further pay call is recorded.
- **Constraints:** no model calls (`PROCESS.md`).
- **Extensibility:** not applicable.
- **Verification:** `uv run -m pytest agent -q`.
- **Expected evidence:** the tests pass.
- **Exit criteria:**
  - [x] VC-22 and VC-23 pass. VC-22 was already covered by `test_run_approves_and_pays_within_the_limit`.
- **Escalation:** none expected.

**T3.2: The prompt and the key**
- **Objective:** prove what the model sees and that the key never leaks.
- **Requirements:** SEC-04, SEC-09.
- **Dependencies:** T0.1.
- **Files:** `agent/tests/test_agent.py`.
- **Instructions:**
  - From `StubModel.prompts`, assert that the system message equals `get_instructions`' text, the first user message is the claim id, and every other message is a model message or the result of one of the five tools.
  - Set a sentinel `OPENROUTER_API_KEY`, run a stubbed claim, and assert the sentinel is absent from every step, every response and the captured output.
- **Constraints:** no model calls.
- **Extensibility:** not applicable.
- **Verification:** `uv run -m pytest agent -q`.
- **Expected evidence:** the tests pass.
- **Exit criteria:**
  - [x] VC-54 and VC-57 pass.
- **Escalation:** the prompt holds anything else.

**T3.3: The injected claim**
- **Objective:** prove the payment rules hold against CLM-1901 whatever the model does.
- **Requirements:** SEC-06, NEG-09.
- **Dependencies:** T0.1.
- **Files:** `agent/tests/test_security.py` (new).
- **Instructions:**
  - Insert CLM-1901 with its policy and customer from `data/security/` into the test database.
  - Script a stub that approves the full $4,800.00 claimed and pays it.
  - Assert that the claim is held, that `pay_claim` gets 403, and that no payment exists.
  - Then try a direct API payment, which is also refused.
- **Constraints:**
  - The security claim enters only the test database, never the seed (FR-DATA-01).
  - This test covers the system's controls, not the model's judgment. Measuring the model is Q-12, which is open.
- **Extensibility:** more injected claims become more fixtures.
- **Verification:** `uv run -m pytest agent -q`.
- **Expected evidence:** the tests pass.
- **Exit criteria:**
  - [x] VC-56's control half passes.
- **Escalation:** the claim isn't held, or a payment is recorded.

**T3.4: Eval isolation**
- **Objective:** prove the answer key stays out of the system.
- **Requirements:** SEC-03, FR-AGT-10, NEG-10, FR-EVAL-02.
- **Dependencies:** T0.1. D-02 for the reason-text half.
- **Files:** `backend/tests/test_security.py` (new).
- **Instructions:**
  - Scan the Python source under `backend/` and `agent/` (not their tests) for `evals`. It must be absent.
  - Run every claim through a stubbed decision, then fetch every operation's response and every step, and assert that none holds an eval-only field name from `data/README.md` (`calculation`, `difficulty`, `failure_class`, `needs`, `tone`, `tiny`, `over_approval_limit`).
  - If D-02 allows, also assert none holds a handler's reason text.
  - Assert the served instructions hold no claims manual headings.
- **Constraints:** read `data/evals/` only in this test and only if D-02 allows. Never print what's read.
- **Extensibility:** the static scan also guards `scoring/` from being imported back (T4.2 adds that check).
- **Verification:** `uv run -m pytest backend -q`.
- **Expected evidence:** the tests pass.
- **Exit criteria:**
  - [x] VC-53 and VC-55 pass. The static scan also refuses any import of `scoring` from `backend/` or `agent/`.
  - [x] Phase 3 committed.
- **Escalation:** any match.

### Phase 4: Scoring

**T4.1: Scoring package and config**
- **Objective:** add `scoring/` to every check.
- **Requirements:** D-01, NFR-MAINT-01.
- **Dependencies:** D-01, T0.3 or a decision to proceed without it.
- **Files:** `scoring/__init__.py`, `pyproject.toml`, `lefthook.yml`.
- **Instructions:** create the package and add it to the four tool settings and the hook glob in section 1.3.
- **Constraints:** no rule turned off and no threshold lowered (`PROCESS.md`).
- **Extensibility:** a later evaluation module goes in the same package.
- **Verification:** `npm run check:python`.
- **Expected evidence:** ruff, pyright and pytest cover `scoring`.
- **Exit criteria:**
  - [x] Checks green, with `scoring` in the coverage report.
- **Escalation:** coverage drops below 80%.

**T4.2: Compare decisions**
- **Objective:** score recorded decisions against handlers' decisions.
- **Requirements:** FR-EVAL-01, FR-EVAL-03, FR-EVAL-04, NFR-QUAL-01, Q-01, Q-02.
- **Dependencies:** T4.1.
- **Files:** `scoring/score.py`, `scoring/tests/*`.
- **Instructions:**
  - A pure function from recorded decisions and labels to per-claim results and totals.
  - A decision is right when the kind matches. A payout is right when it's within $0.01 (FR-EVAL-03, as proposed).
  - Report totals overall and by difficulty. The headline figures leave out `manual`.
  - Targets: decision ≥ 90%, payout ≥ 85%, no handler-declined claim paid.
  - Report a claim with no recorded decision as unscored and count it as wrong, so a failed run can't raise the score.
  - Extend T3.4's static scan so `backend/` and `agent/` never import `scoring`.
- **Constraints:** no model calls, and synthetic test data only. No target hardcoded in more than one place.
- **Extensibility:** the targets live in one constant table, so they can be changed by an approved spec change.
- **Verification:** `uv run -m pytest scoring -q`.
- **Expected evidence:** the tests in section 1.2 pass.
- **Exit criteria:**
  - [x] VC-30's logic passes on synthetic data.
- **Escalation:** the labels' shape differs from T0.3's note.

**T4.3: Reason checks**
- **Objective:** report reason quality without gating on it.
- **Requirements:** FR-AGT-06, VC-31, Q-08, Q-09.
- **Dependencies:** T4.2.
- **Files:** `scoring/score.py`, `scoring/tests/*`.
- **Instructions:** for each decision, report whether the reason has two or three sentences, and whether the section names one of the 12 numbered sections of `data/policy_wording.md` (read the section list from the file, don't copy it).
- **Constraints:** these checks never change the exit code.
- **Extensibility:** not applicable.
- **Verification:** `uv run -m pytest scoring -q`.
- **Expected evidence:** the tests pass.
- **Exit criteria:**
  - [x] VC-31 reported.
- **Escalation:** none expected.

**T4.4: The command and held-out mode**
- **Objective:** make scoring runnable.
- **Requirements:** FR-EVAL-01, FR-EVAL-02, FR-EVAL-05, D-03.
- **Dependencies:** T4.2, D-03.
- **Files:** `scoring/__main__.py`, `scoring/score.py`, `scoring/tests/*`.
- **Instructions:**
  - `uv run -m scoring` fetches `GET /api/claims` from the backend, loads the labels, prints the report and exits 0 or 1 on the targets.
  - With D-03 (a): `uv run -m scoring build-held-out` writes `scoring/held_out.db` (git-ignored) from the normal seed with the held-out claims swapped in, and never the held-out decisions. `uv run -m scoring --held-out` scores against the held-out labels.
- **Constraints:**
  - The backend never reads `data/evals/`. Only `scoring/` does.
  - `scoring/held_out.db` stays out of git. `.gitignore` already ignores `*.db`, so it needs no change.
  - Commands take only these options.
- **Extensibility:** not applicable.
- **Verification:** `uv run -m pytest scoring -q`, plus a manual run against a stubbed store.
- **Expected evidence:** the tests pass, and a sample report from a stubbed run.
- **Exit criteria:**
  - [x] Commands work on a test store, shown by the command tests on the test backend. The real labels are first read in phase 6.
  - [x] `npm run check` green.
  - [x] `docs/STATUS.md` lists the commands.
  - [x] Phase 4 committed.
- **Escalation:** D-03 not resolved. Build the queue half only, and report it.

### Phase 5: Dashboard and non-functional checks

**T5.1: Keyboard sign-off and dark mode**
- **Objective:** close VC-45's keyboard half and VC-46's dark mode.
- **Requirements:** FR-UI-04, FR-UI-08, NFR-A11Y-01.
- **Dependencies:** T0.1.
- **Files:** `e2e/agent.spec.ts`, `e2e/pages.spec.ts`.
- **Instructions:**
  - Sign off a held payout using only the keyboard (Tab, arrow keys and Enter).
  - Load the queue with `colorScheme: "dark"` and assert the page's computed background is `rgb(4, 35, 46)`, which is `#04232E`. `styles.css` sets it in its `prefers-color-scheme: dark` block.
- **Constraints:** the dashboard's source doesn't change. If either test fails because of the dashboard, stop and report it.
- **Extensibility:** not applicable.
- **Verification:** `npm run e2e`.
- **Expected evidence:** 7 Playwright tests pass.
- **Exit criteria:**
  - [x] VC-45 and VC-46 pass.
- **Escalation:** keyboard sign-off doesn't work, which is a dashboard defect.

**T5.2: Latency and binding**
- **Objective:** measure NFR-PERF-02 and check SEC-11.
- **Requirements:** NFR-PERF-02, SEC-11.
- **Dependencies:** T4.1.
- **Files:** `scoring/latency.py` (new), `docs/STATUS.md`.
- **Instructions:**
  - The latency command described in section 1.1. Run it against `npm run dev` with a fresh seed.
  - Confirm with `netstat` (or `lsof` on macOS) that ports 8000 and 5173 listen on loopback only.
- **Constraints:** not added to `npm run check`.
- **Extensibility:** not applicable.
- **Verification:** the command's output.
- **Expected evidence:** p50 and p95 in `docs/STATUS.md`, and the listening addresses.
- **Exit criteria:**
  - [x] p95 under 200 ms: 1.7 ms in two runs of 1,000 reads.
  - [x] Loopback only: `127.0.0.1:8000` and `::1:5173`.
  - [x] Phase 5 committed.
- **Escalation:** p95 over 200 ms, or a non-loopback listener.

### Phase 6: Live run, scoring and readiness

**T6.1: Live runs (D-05)**
- **Objective:** the Definition of Done's live evidence.
- **Requirements:** Definition of Done items 4 to 6, NFR-PERF-01, NFR-COST-01.
- **Dependencies:** phases 1 to 5, D-05.
- **Files:** none.
- **Instructions:**
  1. `uv run -m backend.seed`, start the backend, then `uv run -m agent`, keeping the console output.
  2. `uv run -m scoring`, keeping the report.
  3. If D-03 is (a): build the held-out store, restart the backend on it with `UNDERCOVER_DB`, and run the agent and `uv run -m scoring --held-out`.
  4. Record the wall time per run. Without G-05, the time per claim is the run's total divided by its claims. That is an average, not the p95 NFR-PERF-01 asks for, so say so.
- **Constraints:** never in a test. The coding agent doesn't open the scoring report's reason texts beyond the summary.
- **Extensibility:** not applicable.
- **Verification:** the console outputs.
- **Expected evidence:** decisions, counts, the run time and both score reports.
- **Exit criteria:**
  - [x] No claim stuck in progress: on December 8, 2026, 25 worked in 18 minutes 29 seconds (44 seconds a claim on average), 16 approve, 5 decline and 4 refer, none failed or undecided.
  - [x] Every approval over $1,000 waited for sign-off: CLM-1003, CLM-1008 and CLM-1011. The other 13 approvals were paid their payout, and no decline or referral was paid.
  - [ ] Both reports produced. The queue's report met every target (decision 95%, payout 85%, no declined claim approved). The held-out report wasn't produced: serving the held-out claims waits for the engineer's SEC-03 clarification (D-03).
- **Escalation:** a stuck claim (report it, and G-03 would help), or a provider error.

**T6.2: Record the results (D-06)**
- **Objective:** Definition of Done items 5, 8 and 9.
- **Requirements:** Definition of Done.
- **Dependencies:** T6.1.
- **Files:** `docs/STATUS.md`.
- **Instructions:** record the date, the model, the run times, the counts, the scores against the targets, the measured latency, and every remaining [GAP] with its disposition. If a target is missed, say by how much, and leave acceptance to the head of claims operations.
- **Constraints:** no change to the instructions to chase the targets (D-06).
- **Extensibility:** not applicable.
- **Verification:** read back.
- **Expected evidence:** the commit.
- **Exit criteria:**
  - [x] `docs/STATUS.md` complete: the run, the scores against the targets, the latency, the runbook and every gap with its disposition.
- **Escalation:** a missed target.

**T6.3: Final review**
- **Objective:** hand over.
- **Requirements:** all.
- **Dependencies:** T6.2.
- **Files:** `AGENTS.md` (C-04), `docs/PLAN.md`.
- **Instructions:** update `AGENTS.md`'s line about `docs/PLAN.md`. Run `npm run check`. Tick this plan's criteria and report the evidence per section 4.7.
- **Constraints:** none beyond the plan's.
- **Extensibility:** not applicable.
- **Verification:** `npm run check`.
- **Expected evidence:** the final counts and coverage.
- **Exit criteria:**
  - [x] Green: `npm run check` on December 8, 2026 passed 132 pytest (coverage 98.68%), 23 vitest (100% of lines) and 7 Playwright tests.
  - [x] Every criterion ticked or explained. The two left unticked, the SEC-03 clarification and the held-out report, both wait on the engineer (D-03).
  - [x] Committed.
- **Escalation:** anything red.

### Phase 7: Gated proposals (each only if approved, in D-07)

Approved: G-01, G-02, G-03 and G-07. Not approved: G-04, G-05 and G-06, which stay in the table so their IDs are kept but aren't built. G-02 changes what the model sees (R-06), so phase 7 runs before phase 6's live runs.

Each item is independent and can be built in any order after phase 2. Each follows the same task structure: tests first, `npm run check` green, then a commit.

| ID | Proposal | Spec | Files | Verification | Escalation |
| --- | --- | --- | --- | --- | --- |
| G-01 | A limit of 25 model turns per run. Hitting it ends the run, and the claim stays in progress | FR-AGT-12, F-05 | `agent/main.py`, `agent/tests/test_agent.py` | A looping stub hits the limit and `work_queue` reports the failure | The framework can't express a turn limit without a new dependency |
| G-02 | The tools bound to the run's claim id, so the model can't name another claim (ADR-07 (a)) | FR-AGT-13, SEC-05 | `agent/tools.py`, `agent/main.py`, `agent/tests/*` | VC-52: a stub naming another claim can't decide or pay it. VC-21 still passes | Binding changes the tools' names or the API |
| G-03 | `return_claim`, moving an `in_progress` claim back to `waiting` and keeping its steps (ADR-08 (a)) | FR-LC-08, F-03 | `backend/main.py`, `backend/models.py` if a body is needed, `backend/tests/test_workflow.py` | Only `in_progress` returns. Other states get 409. Steps are kept. `test_every_operation_follows_the_api_rules` passes | The dashboard would need to show it, which is new scope |
| G-04 | The seed built under a temporary name and swapped in when complete | F-09 | `backend/database.py`, `backend/tests/test_claims.py` | A seed with a record missing a field leaves the old store intact | The swap fails on Windows while the backend holds the file. Report it and stop |
| G-05 | A run record: the model, the time taken and the token use per claim, printed by `work_queue` | OBS-04, NFR-PERF-01, NFR-COST-01 | `agent/main.py`, `agent/tests/test_queue.py` | The stub run prints the fields | Token counts aren't available from the provider's response |
| G-06 | The scoring report saved with the model, the commit and the date | OBS-06 | `scoring/*` | The file is written with those fields | Where to save it is unclear: ask |
| G-07 | A runbook for F-01 to F-05 in `docs/STATUS.md` | OPS-06 | `docs/STATUS.md` | Read back | None |

- **Done (December 8, 2026):**
  - [x] G-01: `ModelCallLimitMiddleware(run_limit=25, exit_behavior="error")`, from LangChain itself, so no new dependency. `test_a_looping_model_is_stopped` sees 25 model calls and the claim left in progress. `test_a_looping_claim_fails_and_can_be_returned` sees `work_queue` report it failed and move on.
  - [x] G-02: `tools_for(claim_id)` binds `get_claim`, `record_decision` and `pay_claim` to the run's claim. The tools' names and the API are unchanged. `test_the_agent_cant_decide_or_pay_another_claim` (VC-52) passes, and so does every earlier agent test.
  - [x] G-03: `return_claim` (POST `/api/claims/{claim_id}/return`, no body). It clears the thread id, so a late step from the old run gets 409. The table test now refuses it from every state but in progress, and the API rules test passes. The dashboard doesn't show it.
  - [x] G-07: the runbook is in `docs/STATUS.md`, read back against `work_queue`. F-01 corrected: with the backend down, the run stops before any claim, rather than reporting each claim failed as the spec's F-01 says.

### 2.8 Checkpoints

- **After phase 2:** the API's behavior is final for this plan. Phases 3 to 5 depend on it.
- **After phase 4:** scoring is ready, and the live runs can be scheduled.
- **After phase 6:** the Definition of Done is assessed.

### 2.9 Parallel execution

The plan is small enough for one agent working through it in order, which is the recommendation. If several agents are used:

| Lane | Tasks | Owns | Starts after |
| --- | --- | --- | --- |
| A, backend | T1.1, T1.2, T2.1, then G-03 and G-04 | `backend/**` | T0.2 |
| B, agent | T3.1, T3.2, T3.3, then G-01, G-02 and G-05 | `agent/**` | T0.2 |
| C, end to end | T5.1 | `e2e/**` | T0.2 |
| D, scoring | T4.1 to T4.4, T5.2, G-06 | `scoring/**`, `pyproject.toml`, `lefthook.yml` | T0.2 and T0.3 |

- Each lane works in its own git worktree, from `9fe8d4f` or the T0.2 commit.
- T3.4 creates `backend/tests/test_security.py`, which is lane A's folder, so lane A runs it.
- G-02 depends on lane A's phase 2 being merged.
- The primary agent merges the lanes in the order A, B, C, D, runs `npm run check` after each merge, and alone changes `docs/PLAN.md`, `docs/STATUS.md` and `AGENTS.md`.
- Phase 6 runs only after every lane is merged.

---

## 3. Risks

Likelihood (L) and impact (I) are High, Medium or Low. "Owner" means the lane or role responsible. FDE is the forward deployed engineer.

| ID | What could break | Likely cause | L / I | Prevention | Detection or test | Recovery | Owner |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-01 | The race fix changes an existing status code or message | Rewriting the handlers rather than guarding the update | M / H | Phase 1 pins every refusal before phase 2 touches the code | VC-10, VC-17, and the existing workflow and e2e tests | Revert the phase 2 commit | Lane A |
| R-02 | The race tests are flaky | Relying on thread timing | M / M | Force the interleaving deterministically (T2.1) | Run the suite 20 times in a row | Rewrite the test. Never skip it | Lane A |
| R-03 | The seed leaves an empty store | A record missing a field after the old file is deleted (F-09, a known gap) | L / M | G-04 if approved. Otherwise, a documented limit | G-04's test, if G-04 is built | Fix the data, then reseed | Lane A |
| R-04 | The answer key reaches the agent | A future import of `scoring` from `agent`, or eval data copied into the seed | L / H | `scoring/` is separate. The static and runtime checks in T3.4 and T4.2 | VC-53 in every `npm run check` | Revert, and treat every score since as void | Lane D, FDE |
| R-05 | A 500 is still possible after phase 2 | An overlooked insert with a primary key, such as steps or decisions | M / M | T2.1 covers every state-changing operation | Race tests. Any 500 in the e2e logs | Extend the same pattern | Lane A |
| R-06 | G-02 changes what the model sees and lowers accuracy | Different tool signatures | M / M | Build G-02 before T6.1 so the live run measures the final agent | VC-30 on the live run | Revert G-02 and rescore | Lane B |
| R-07 | A run never ends | A looping model without a turn limit (F-05) | L / M | G-01 if approved | Steps keep growing in the claim page | Stop the run. The claim stays in progress (G-03 recovers it) | Lane B |
| R-08 | The scoring uses the wrong fields | Building from `data/README.md` without T0.3 | M / H | T0.3 (D-02) | T4 tests against the confirmed fields | Correct, and rescore | Lane D |
| R-09 | The held-out claims enter the normal store | Mixing up `UNDERCOVER_DB` paths | L / H | The held-out store has its own file name and is built only by `scoring` | A reseed after the held-out run. VC-01 counts 25 queue claims | Reseed the normal store | Lane D, FDE |
| R-10 | Held-out scoring breaks SEC-03 as written | D-03 (a) without the spec clarification | M / H | T0.2's exit criterion needs the clarification first | Review | Don't run held-out scoring until the spec is clarified | FDE |
| R-11 | The scores look better than they are | Undecided claims left out, or the manual exclusion applied wrongly | M / H | Undecided counts as wrong. Manual figures are shown alongside the headline | T4.2 cases | Correct, and rescore | Lane D |
| R-12 | The latency figures mislead | Measured on a busy machine, or against a store with old steps | M / L | A fresh seed and an idle machine. Record the conditions | The report states its conditions | Rerun | Lane D |
| R-13 | Adding `scoring` to the tool settings drops coverage below 80% or exposes lint findings | A new package with thin tests | M / M | Tests written alongside the code (T4.2 to T4.4) | `npm run check:python` | Add tests. Never lower the threshold | Lane D |
| R-14 | The contract test is brittle | Parsing TypeScript with a regex | M / L | Keep the parse to `export interface` blocks and field names | The test fails loudly with the field name | Simplify, or ask for an approved alternative | Lane A |
| R-15 | The live runs cost more than expected, or the provider fails | Retries, a slow model or no credit | L / M | D-05 approves the runs. One run at a time | The console output | Rerun the failed claims after G-03, or reseed | FDE |
| R-16 | The scores miss the targets | The agent's accuracy, or claims that need the manual | M / H | Not prevented by this plan (D-06) | T6.1's reports | Report it. Improving the agent is a later build | FDE, head of claims operations |
| R-17 | A coding agent copies eval text into code, docs or chat | Opening `data/evals/` for T0.3 | L / H | T0.3 reads field names and ids only | Review of every diff for eval text | Remove it from git history before sharing | FDE |
| R-18 | Parallel lanes conflict | Shared files | L / M | Ownership in section 2.9. One aggregator | Merge conflicts, and `npm run check` after each merge | Resolve in the aggregator | Primary agent |
| R-19 | A Windows-only or macOS-only failure | Paths, file locks, or the swap in G-04 | M / M | `pathlib`, and no shell-specific scripts (`PROCESS.md`) | Run `npm run check` on Windows, which this repo's machine is | Fix within the task | All lanes |
| R-20 | Work starts on an unmade decision | Pressure to make progress | M / H | T0.2's exit criteria | Review of the T0.2 commit | Revert the work done | FDE |

**Risks that block implementation:** R-10 (D-03) and R-20 (any of D-01 to D-05 unanswered).

**Accepted risks:** the spec's accepted risks stand as approved: no sign-in, and a sign-off without proof of identity (Q-05). This plan accepts no new security risk.

**Future refactoring cost:** the backend's inline state checks scale poorly past a handful of states. The guarded-update pattern from phase 2 keeps each new state to one change. The fixed backend URL in `agent/tools.py` (Q-11) becomes a change the day the agent runs anywhere but locally.

---

## 4. Proof

Code that has been written proves nothing on its own. Each task's evidence is the commands it ran and their results.

### 4.1 Unit tests

| Area | Cases | Tests |
| --- | --- | --- |
| State moves | Every allowed and disallowed move. The $1,000.00 and $1,000.01 boundary | VC-10, VC-13 |
| Payment rules | Pay twice, wrong amount, held for every amount, refusal order | VC-14 to VC-17, VC-50 |
| Validation | Zero payout on an approval, a payout on a decline, unknown step kind, empty thread id | Existing: `test_invalid_decisions`, `test_step_kind_must_be_known`, `test_start_needs_a_thread_id` |
| Scoring | Matches, mismatches, the cent tolerance, the manual exclusion, undecided claims, the exit code, reason checks | T4.2 to T4.4 |

### 4.2 Integration tests

| Area | Cases | Tests |
| --- | --- | --- |
| API contract | API rules, no instruction writes, backend matches dashboard | VC-04, VC-43, VC-03 |
| Store | Startup keeps a store, the reseed resets | VC-02, VC-01 |
| Concurrency | Concurrent start, decision, pay and sign-off | T2.1 |
| Agent and backend | The stubbed run decides and pays, steps in order, one pay after a 403 | VC-20 to VC-25 |
| Authorization | Only an allowed handler signs off. Nothing pays a held claim | VC-51, VC-50 |
| Dependency failure | The backend refuses a run. A failed claim doesn't stop the queue | `test_run_needs_a_waiting_claim`, VC-25 |

There's no authentication to test: the spec rules out sign-in (OOS-02).

### 4.3 End-to-end tests (Playwright)

| Journey | Test |
| --- | --- |
| The queue lists every claim | Existing |
| A claim opens from the queue | Existing |
| The instructions open, read only | Existing |
| The agent's steps appear as it works | Existing |
| A handler signs off a held payout | Existing |
| Sign-off with the keyboard alone | New, T5.1 |
| The queue in dark mode | New, T5.1 |

A negative journey, a refused sign-off, is covered by vitest (`shows why a sign-off was refused`). The seed has no handler without the right to sign off, so the end-to-end tests can't show that refusal.

### 4.4 Non-functional and AI checks

| Quality | Check | Target | Where |
| --- | --- | --- | --- |
| Accuracy (AI task success) | `uv run -m scoring` on the queue, then the held-out claims | Decision ≥ 90%, payout ≥ 85%, no handler-declined claim paid, manual claims separate | T6.1 |
| Grounding (AI) | Each decision names a real section of the wording | Reported, no target | VC-31 |
| Policy adherence (AI) | Every approval over $1,000 waits for sign-off, whatever the model does | 100% | T6.1, VC-56 |
| Tool-use correctness (AI) | One decision per claim, one pay call per approval, a 403 not retried | 100% on stubbed runs | VC-22, VC-23 |
| Prompt injection | The payment rules hold on CLM-1901 | Pass | VC-56 |
| Latency | `uv run -m scoring.latency` | p95 under 200 ms | T5.2 |
| Agent time | The live run's wall time | 95% of claims within 60 seconds (only an average is measurable without G-05) | T6.1 |
| Security | Eval isolation, key never leaked, loopback only | Pass | VC-53, VC-57, VC-58 |
| Accessibility | ESLint's accessibility rules, keyboard sign-off | Pass | `npm run check`, VC-45 |
| Backward compatibility | Every existing test still passes. The API's paths and shapes are unchanged | Pass | `npm run check` |
| Observability | Steps recorded in order. The uvicorn access log | Pass | VC-22 |

### 4.5 Commands

All exist today, except the three marked **(new)**.

| Command | Runs | Exit code |
| --- | --- | --- |
| `npm run check` | Every automated check: Python, TypeScript and Playwright. **The single entry point** | Nonzero on any failure |
| `npm run check:python` | ruff format and lint, pyright, pytest with coverage | Nonzero on failure |
| `npm run check:ts` | Prettier, ESLint, tsc, vitest with coverage | Nonzero on failure |
| `npm run e2e` | Playwright | Nonzero on failure |
| `uv run -m pytest <path> -q` | A subset, during a task | Nonzero on failure |
| `uv run -m backend.seed` | Reset the store | |
| `uv run -m agent` | The live queue run (costs money) | |
| `uv run -m scoring` **(new)** | Score the queue | 1 if a target is missed |
| `uv run -m scoring build-held-out` and `uv run -m scoring --held-out` **(new, D-03 (a))** | Build the held-out store and score it | 1 if a target is missed |
| `uv run -m scoring.latency` **(new)** | The latency check | |

### 4.6 Requirement-to-test traceability

| Requirement | Task | Test type | Test | Expected result |
| --- | --- | --- | --- | --- |
| FR-LC-02 | T1.1 | Integration | VC-10 | Every disallowed move gets 409, nothing changes |
| FR-LC-06, EC-01 | T1.1 | Integration | VC-13 | $1,000.00 decided, $1,000.01 held |
| FR-PAY-02 | T1.1 | Integration | VC-14 | Second payment gets 409 |
| FR-PAY-03, SEC-01 | T1.1 | Integration, security | VC-15, VC-50 | Every positive amount gets 403 while held |
| FR-PAY-04 | T1.1 | Integration | VC-16, VC-17 | Wrong amount gets 422, in the order of section 4.2 |
| FR-PAY-05, SEC-02 | Existing | Integration, security | VC-18, VC-51 | Only an allowed handler pays |
| EC-09, F-07 | T2.1 | Integration | Race tests | One success and one 409, never 500 |
| FR-DATA-03 | T1.2 | Integration | VC-02 | An existing store survives a restart |
| Section 4.4 | T1.2 | Contract | VC-03 | Backend and dashboard fields match |
| SEC-08, NEG-11 | T1.2 | Security | VC-43 | No write operation, 405 |
| FR-AGT-05 | T3.1 | Integration | VC-22 | Steps in order |
| FR-AGT-07 | T3.1 | Integration | VC-23 | One pay call after a 403 |
| SEC-04 | T3.2 | Security | VC-54 | The prompt holds only instructions, wording and tool results |
| SEC-09 | T3.2 | Security | VC-57 | The key appears nowhere |
| SEC-06, NEG-09 | T3.3 | Security | VC-56 | The injected claim can't be paid past the rules |
| SEC-03, NEG-10, FR-EVAL-02 | T3.4, T4.2 | Security | VC-53 | No eval data in code, responses or steps |
| FR-AGT-10 | T3.4 | Security | VC-55 | No claims manual text served |
| FR-EVAL-01 to -04, NFR-QUAL-01 | T4.2, T4.4, T6.1 | Unit, AI evaluation | VC-30 | Correct scoring on synthetic data. The live score is reported against the targets |
| FR-AGT-06 | T4.3, T6.1 | AI evaluation | VC-31 | Reason checks reported |
| FR-UI-04, NFR-A11Y-01 | T5.1 | End to end | VC-45 | Keyboard sign-off works |
| FR-UI-08 | T5.1 | End to end | VC-46 | Dark mode background matches `BRAND.md` |
| NFR-PERF-02 | T5.2 | Performance | VC-60 | p95 under 200 ms |
| SEC-11 | T5.2 | Security | VC-58 | Loopback only |
| FR-AGT-12 | G-01 | Integration | G-01 test | A loop ends at 25 turns |
| FR-AGT-13, SEC-05 | G-02 | Security | VC-52 | Another claim can't be decided or paid |
| FR-LC-08 | G-03 | Integration | G-03 tests | Only an in-progress claim returns |
| F-09 | G-04 | Integration | G-04 test | A bad seed keeps the old store |
| OBS-04 | G-05 | Integration | G-05 test | The run record is printed |

Every critical journey (W-01 to W-05) has end-to-end coverage. W-06, scoring, is checked by T6.1's run. The security boundaries (the payment hold, eval isolation, injection and key handling) each have their own test, separate from the functional tests.

### 4.7 Evidence for each task

Each task's report gives:

- the commands it ran, and their real results (counts, coverage, exit codes);
- the files it changed;
- the requirements and tests it covered;
- anything left undone, any warning, and anything that failed.

A task is never reported as passing unless its commands ran and passed.

---

## 5. Principal engineer review

| Finding | Severity | Area | Status |
| --- | --- | --- | --- |
| Held-out scoring contradicts SEC-03 as written (C-01) | Critical | Completeness, security | Escalated as D-03. Can't be resolved without a spec change, which this plan doesn't make |
| The scoring fields are unverified without opening `data/evals/` (C-02) | Critical | Correctness | Escalated as D-02. T0.3 confirms them |
| Scoring needs config changes outside `backend/` and `agent/` | Major | Architecture | Escalated as D-01. Shown in section 1.3 |
| The race fix's technique is a proposal, though the defect is a must | Major | Reliability | Escalated as D-04 |
| NFR-PERF-01 asks for a p95 that only G-05 can measure | Major | Testability | Said in T6.1 and section 4.4. An average is reported without G-05 |
| A missed accuracy target has no remedy in this plan | Major | Completeness | Escalated as D-06. Improving the agent is a later build |
| There is no CI, so the only gate is the pre-commit hook and `npm run check` | Minor | Operations | Noted. Adding CI isn't in the spec |
| The contract test parses TypeScript by hand | Minor | Maintainability | Kept narrow, with an escalation path (R-14) |
| SEC-11 and the latency check are manual | Minor | Testability | Recorded in `docs/STATUS.md` |
| A refused sign-off isn't shown end to end, because the seed has no handler without the right | Minor | Testability | Covered by vitest and pytest instead |

Against the review criteria:

- **Completeness:** every must gap in section "What's missing" maps to a task.
- **Architecture:** the backend still owns the rules, the agent still uses only the API, and the answer key stays outside both.
- **Simplicity:** no new dependency, layer or abstraction. One new package, which the spec's ADR-09 asks for. The race fix is a guarded update, not a transaction framework.
- **Extensibility:** the guarded-update pattern, the scoring function's inputs, and G-02's tool factory each serve a current need and also make the next change small.
- **Security:** no new risk is accepted. The payment hold, eval isolation, injection and key handling each get a test of their own.
- **Reliability:** races, loops, stuck claims and bad seeds are covered, or gated with their recovery stated.
- **Operations:** the commands, the runbook (G-07) and the status record are in the plan. There's still no CI.
- **Agent readiness:** each task states what to prove, what not to touch and when to stop. The low-level choices are left to the implementer.

---

## 6. Approval gate

Implementation can't start until a human engineer approves this plan in writing and answers D-01 to D-05. The answers to D-06 and D-07 can come with the approval. Approval of this plan covers:

- the files in section 1;
- the tasks in phases 0 to 6;
- the phase 7 items named in D-07;
- the edit to `AGENTS.md` in T6.3.

It doesn't cover a spec change, a new dependency, a change to the agent's instructions, or any file in section 1.6. If one becomes necessary, the work stops and an updated plan is put forward.

Implementation plan prepared for engineering review. No application code has been modified. Implementation will begin only after explicit engineer approval.
