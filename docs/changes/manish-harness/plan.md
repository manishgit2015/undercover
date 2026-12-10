# Plan: getting ready for harder claims

| | |
| --- | --- |
| Change | `manish-harness`, on the branch of the same name |
| Intent | `docs/changes/manish-harness/intent.md`, from the head of claims operations with the IT team, with the engineer's clarifications of December 10, 2026 |
| Specification | `docs/SPEC.md`, and the area files it touches: `agent.md`, `claims.md`, `api.md`, `data.md`, `dashboard.md`, `scoring.md`, `security.md`, `operations.md`, `architecture.md`, `governance.md` |
| Status | **Approved by the forward deployed engineer on December 10, 2026, as recommended:** decisions D-01 to D-17, the changes to the protected paths in section 4, and the spend on the live runs in phase 6 (D-17). Being implemented |
| Written | December 10, 2026 |

## 1. What this change builds

Today our code organizes the agent's work. `work_queue()` loops over the waiting claims in id order, gives the agent one claim at a time with the whole policy wording in its prompt, and leaves a claim that fails stuck in progress until an operator returns it.

This change hands the organizing to the agent:

- **A queue agent** runs the whole queue in one run. It looks at the waiting claims, writes a to-do list, chooses the order, hands each claim to a claim agent, retries a claim that failed, and finishes with a summary for the handlers. A run can be capped, for example at five claims for a cheap trial.
- **A claim agent** works one claim from a clean start, as the agent does today, but it looks up the sections of the policy wording and the claims manual it needs, instead of being given the whole wording. Each section it reads is shown on the claim page.
- **The backend** stores the runs and their to-do lists, serves the wording and the manual a section at a time, and counts each claim's failures. A claim that fails once goes back in the queue, and a claim that fails twice moves to a new state, "left for a handler".
- **The dashboard** shows the current run's to-do list and summary on the queue page, what the agent read on each claim page, and both sets of instructions on the instructions page.
- **Scoring** counts the manual claims toward the targets, now that the agent can read the manual.
- **The default model** becomes DeepSeek V4.1 Flash.

The backend still enforces every rule: the payment hold, one decision and one payment per claim, and the claim's states. The agents can't get round them.

## 2. How it fits together

```text
uv run -m agent [--cap N]
  └─ queue agent (create_agent, queue instructions)
       tools: list_claims, write_todos, work_claim
       └─ work_claim(claim_id)   our code, not the model
            ├─ checks the run's cap
            ├─ claim agent (create_agent, claim instructions, a fresh start)
            │    tools: get_claim, get_policy, get_claim_history,
            │           list_sections, read_section, record_decision, pay_claim
            ├─ on an error or no decision: fail_claim
            └─ returns one line built from the backend's record
  └─ after the queue agent ends: check for missed claims, then finish_run(summary)

uv run -m agent CLM-1001
  └─ work_claim(CLM-1001) alone, with no run or to-do list
```

The one-line report comes from the backend's record of the claim (its state, decision, payout and payment), not from the claim agent's own words. So whatever a claim's documents say, they can't put instructions into the queue agent's context.

## 3. Decisions for approval

Each decision has a recommendation. The engineer approved every recommendation on December 10, 2026.

| ID | Decision | Recommendation | Alternatives and trade-offs |
| --- | --- | --- | --- |
| D-01 | How to build the to-do list, the subagent and the lookup | **Our own code on LangChain's `create_agent`**, as today: our own `write_todos`, `work_claim`, `list_sections` and `read_section` tools, and LangChain's `ModelCallLimitMiddleware` and `ModelRetryMiddleware` | Deep Agents is installed for the labs and has all of these built in, but the intent says not to add another agent framework. LangChain's `TodoListMiddleware` keeps the list in the agent's memory, where the dashboard can't see it |
| D-02 | How the queue agent hands a claim to a claim agent | **A `work_claim` tool that runs the claim agent in our code**, waits for it, and returns one line built from the backend's record | Letting the queue agent read the claim agent's final message would be simpler, but would let a claim's documents reach the queue agent |
| D-03 | Where the cap is enforced | **In `work_claim`**: a claim not yet started in this run is refused once the cap is reached. A retry of a claim this run already started doesn't take a place. A run with no `--cap` is capped at the number of claims waiting when it starts | Telling the model the cap in its instructions alone would let it overrun. Enforcing it in the backend would need the backend to know which run started each claim |
| D-04 | Where failures are counted | **In the backend**: a new `fail_claim` operation moves an in-progress claim back to waiting and counts the failure, and moves it to `left_for_handler` on the second. The claim keeps its steps, and its thread id is cleared, so a late step from the failed attempt is refused | Counting in the agent's code would lose the count when the process stops, and the clarification counts failures across runs |
| D-05 | What counts as a failure | **An exception from the claim agent** (a timeout, a provider error, the 25-turn limit or a refused backend call), **or a claim agent that ends without a decision**. A claim that's decided isn't retried | Retrying decided claims would risk a second decision, which the backend refuses anyway |
| D-06 | Claims left in progress by a run that stopped | **`start_run` recovers them**: it marks any earlier run still marked running as stopped, and fails each claim in progress with the reason "The run working it stopped partway", which counts one failure (clarification). One run at a time, as today (NFR-CONC-01) | Doing this in the agent's code would leave a gap between the check and the start |
| D-07 | An approval the claim agent didn't pay | **`work_claim` pays it** with the recorded payout when the claim is decided, approved within the limit and unpaid, for example when the model failed between deciding and paying. The backend checks the amount and the hold as for any payment | Leaving it unpaid would strand it, since a decided claim isn't retried and handlers can only sign off held payouts |
| D-08 | The check for missed claims | **Our code, after the queue agent ends**: if places are left under the cap and claims are still waiting, or a claim this run started is back waiting, the queue agent is sent the list and asked to work them. At most two reminders. Any claim still missed is named in the run's summary and on the console | A tool the model must remember to call could be skipped. A middleware hook would be harder to read and test |
| D-09 | The to-do list | **Stored in the backend for each run, replaced in full by each `write_todos` call**, with items of text and a status of `to_do`, `in_progress`, `done` or `left_for_handler`. The queue page shows the latest run | Items tied to claim ids would be more structured, but the list is the agent's plan, in its own words |
| D-10 | How the agent reads the wording and the manual | **Two backend operations**: `list_sections` gives the contents of both documents (document, number and title), and `read_section` gives one section. The wording and the manual are stored at seed time, from `data/policy_wording.md` and `data/claims_manual.md`. Neither instruction file contains either document | Full-text search would find words a contents page misses, but adds a search tool for 26 sections. A handler works from the contents |
| D-11 | Showing what the agent read | **A new step kind, `read`**: the result of `read_section` is recorded as a `read` step that starts with the document, number and title. The claim page lists them | Parsing tool calls in the dashboard would tie it to the agent's tool names |
| D-12 | The instructions | **Two files, `backend/instructions/queue.md` and `backend/instructions/claim.md`**, replacing `backend/instructions.md`. `get_instructions` returns both. Both are written from the wording and the manual only. This moves a protected path, so `docs/REVIEW.md`'s protected-paths list changes with it | One file with both parts would keep the path, but each agent would read the other's instructions |
| D-13 | The model | **`deepseek/deepseek-v4.1-flash` with low reasoning effort**, unless `MODEL_NAME` is set. Each model call times out after 120 seconds, and `ModelRetryMiddleware` retries a failed call twice with backoff before the claim counts as failed | Without a timeout, a hung provider would stall the run |
| D-14 | Turn limits | **25 model calls for a claim agent**, as today (FR-AGT-12). **20 plus 5 for each place under the cap for the queue agent**, so a run of 25 claims allows 145 | One fixed limit would either stop long runs or let a looping queue agent run up costs |
| D-15 | One named claim | **`uv run -m agent CLM-1001` runs `work_claim` alone**: the same claim agent and failure handling, with no run and no to-do list | Making it a run capped at one would show it on the queue page, but adds a run for every manual retry |
| D-16 | `return_claim` | **Kept, unchanged**, for an operator. It doesn't count a failure | Removing it would leave no way to return a claim without counting a failure |
| D-17 | The live runs | **The capped trial of five claims (the intent), then a full queue run and scoring (`docs/REVIEW.md` section 6.3)**, both on the default model, at a few cents. The engineer approves the spend when the plan is approved | Only the trial would meet the intent but leave the change without the scoring run the review requires |

## 4. What changes in the specification

The intent changes these parts of the specification, and the clarifications settle the rest:

| Today | After this change | Why |
| --- | --- | --- |
| OOS-01: the manual is out of scope. FR-AGT-10: the agent must never be given it. VC-55 tests that | The agent looks up sections of the manual and the wording. A new verification case checks that neither instruction file contains either whole document | The intent asks for it |
| FR-AGT-03: the instructions are followed by the whole wording | The instructions hold no document. The agent reads sections with `list_sections` and `read_section` | The intent asks for it |
| FR-AGT-08: `work_queue` works claims in id order | The queue agent chooses the order. Q-04 (queue order) is closed | The intent asks for it |
| FR-AGT-09: `openai/gpt-6-luna` | `deepseek/deepseek-v4.1-flash` | The intent asks for it |
| FR-LC-01: four states | Five, with `left_for_handler` | Clarification 1 |
| FR-EVAL-04 and Q-02: manual claims don't count toward the targets | They count | Clarification 2 |
| SEC-04 and R-AGT-04: the context holds the instructions, the wording and tool results, and never the manual | The context holds the instructions and the results of its own tool calls, including the sections it read | The intent asks for it |
| F-02 to F-05: a failed claim stays in progress until an operator returns it | It goes back to waiting and is retried, or is left for a handler after two failures | The intent and clarification 3 |

The business rules don't change: the payment hold and sign-off over $1,000, one decision and one payment per claim, the payout amount and the claim's states other than the new one.

These are protected paths (`docs/REVIEW.md`, R-PROC-03). The forward deployed engineer approved their change with this plan on December 10, 2026:

- `docs/SPEC.md` and `docs/specs/`: the changes above.
- `backend/instructions.md`, moving to `backend/instructions/` (D-12).
- `docs/REVIEW.md`: R-AGT-02 and R-AGT-04 for the new tools and context, the instructions path in the protected-paths list and in section 6.3.

`data/` doesn't change. The answer key in `data/evals/` isn't opened, and the instructions are written from `data/policy_wording.md` and `data/claims_manual.md` only.

## 5. Phases

Each phase ends with `npm run check` green, its criteria ticked, the specification and `docs/STATUS.md` updated for what it built, and a commit. Tests never call a model: the agent tests use the stub chat model in `agent/tests/`.

### Phase 1: the backend's runs, to-do lists, failures and sections

**Why first:** everything else stands on it. The agents and the dashboard only call the backend, so the backend's new operations and rules can be built and tested before any agent uses them.

- **Store** (`backend/database.py`): `claims` gains `failures` (a count, starting at 0) and `failure` (the last reason). `settings` gains the manual. New tables `runs` (id, started and finished times, cap, model, status `running`, `finished` or `stopped`, summary) and `todos` (run, position, text, status). The seed reads `data/claims_manual.md` as well.
- **Models** (`backend/models.py`): the `left_for_handler` state. `Claim` gains `failures` and `failure`. New `Run`, `Todo`, `Section` and `SectionRef` shapes, and their requests.
- **Operations** (`backend/main.py`), each following the API rules:
  - `fail_claim`, POST `/api/claims/{claim_id}/fail` with a reason (D-04).
  - `start_run`, POST `/api/runs` with the cap and the model, which recovers stopped runs and stuck claims (D-06).
  - `write_todos`, POST `/api/runs/{run_id}/todos` with the whole list (D-09).
  - `finish_run`, POST `/api/runs/{run_id}/finish` with the summary.
  - `get_latest_run`, GET `/api/runs/latest`, with its to-do list. 404 before any run.
  - `list_sections`, GET `/api/sections`, and `read_section`, GET `/api/sections/{document}/{number}` (D-10).
- **Dashboard types** (`dashboard/src/api.ts`, `format.ts`, `QueuePage.tsx`): the new fields and the new state, with a "Left for a handler" tile, so the contract test and the type check keep passing. The panels come in phase 4.

Success criteria:

- [x] `fail_claim` on an in-progress claim moves it to waiting with `failures` 1 and the reason, and clears its thread id, so a late `record_step` from the failed attempt gets 409.
- [x] A second `fail_claim` on the same claim moves it to `left_for_handler` with `failures` 2. A claim left for a handler refuses `start_claim`, `record_decision`, `pay_claim` and `return_claim` with 409.
- [x] `fail_claim` on a claim that isn't in progress gets 409 and changes nothing. Two `fail_claim` requests at once: one succeeds and the other gets 409 (`test_races.py`).
- [x] `start_run` records the cap, the model and the start time with status `running`. A cap below 1 gets 422.
- [x] `start_run` marks an earlier run still running as `stopped`, and fails each claim in progress with "The run working it stopped partway", counting one failure.
- [x] `write_todos` replaces the run's list in order. An unknown status gets 422, and a run that isn't running gets 409. `get_latest_run` returns the newest run with its list, and 404 before the first run.
- [x] `finish_run` records the summary and the finish time with status `finished`. A second `finish_run` gets 409.
- [x] `list_sections` returns the wording's 12 sections and the manual's 14, in order, each with its document, number and title. `read_section` returns one section's text. An unknown document or number gets 404.
- [x] A reseed clears runs, to-do lists and failure counts. Nothing from `data/evals/` or `data/security/` is stored (`test_security.py` still passes).
- [x] `test_every_operation_follows_the_api_rules` passes with the new operations, and `test_the_dashboards_types_match_the_backends_models` passes with the new shapes.
- [x] The queue page shows a "Left for a handler" tile and chip (vitest).
- [x] `npm run check` is green.
- [x] Specification: `claims.md` (five states, the failure rules, the new edge cases and verification cases), `api.md` (the operations and shapes), `data.md` (the manual in the seed, the new tables). `docs/STATUS.md`.

### Phase 2: the claim agent looks things up, and fails safely

**Why now:** the claim agent is what decides claims, so it should work the new way, with its own failure handling, before a queue agent starts calling it.

- **Instructions** (D-12): `backend/instructions/claim.md`, rewritten from the wording and the manual to work a claim by looking things up: start from the contents, read the benefit's section, the general exclusions and section 10 of the wording, and the manual's sections on the decisions, documents, the payout, interpretation, disagreements, repeat claims and meals without receipts where they apply. `backend/instructions/queue.md`, for the queue agent in phase 3: look at the waiting claims, write the to-do list, work each claim, keep the list current, retry a claim that failed once, and finish with a short summary. `get_instructions` returns both, as `queue` and `claim`. Neither holds a whole document.
- **Tools** (`agent/tools.py`): `list_sections` and `read_section`, named after their operations. The claim's own tools stay bound to its id.
- **Steps** (`agent/main.py`): a `read_section` result is recorded as a `read` step (D-11). The `read` kind is added to the backend's and the dashboard's step kinds.
- **The model** (D-13): the new default, a 120-second timeout per call, and `ModelRetryMiddleware` with two retries.
- **`work_claim(claim_id)`** in `agent/main.py`: starts the claim agent, and on an exception or no decision calls `fail_claim` (D-05). It pays an approved, unpaid claim within the limit (D-07), and returns one line built from the backend's record, such as `CLM-1001  approve  $420.00  paid`, `CLM-1003  approve  $3,750.00  waiting for sign-off`, `CLM-1009  failed: timed out, back in the queue (1 of 2)` or `CLM-1009  failed twice: left for a handler`.
- **The command**: `uv run -m agent CLM-1001` runs `work_claim` and prints its line (D-15).

Success criteria:

- [x] `get_instructions` returns `queue` and `claim`. Neither contains a heading of the wording or of the manual (replaces `test_the_agent_is_never_given_the_claims_manual`), and the product still never names `data/evals` (`test_the_product_never_names_the_eval_data_or_imports_scoring`).
- [x] With a stub model that calls `list_sections`, then `read_section` for manual section 9, then decides: the claim's steps include a `read` step that starts "Manual section 9: Repeat claims", and the decision is recorded.
- [x] The model's prompt holds only the claim instructions and the results of its own tool calls (`test_the_model_sees_only_its_instructions_and_its_tools`, updated).
- [x] The tools are named after backend operations, seven of them (`test_tools_are_named_after_backend_operations`, updated), and the agent still can't decide or pay another claim (`test_the_agent_cant_decide_or_pay_another_claim`).
- [x] `work_claim` on a claim the stub approves for $420: it's decided and paid, and the line says so.
- [x] A stub model that raises: the claim is waiting with `failures` 1, and the line says it's back in the queue. A second failure leaves it for a handler, and the line says so.
- [x] A stub that ends without deciding counts as a failure. A stub that loops is stopped after 25 model calls and counts as a failure.
- [x] A stub that approves within the limit and ends without paying: `work_claim` pays the recorded payout. A stub that approves over the limit: nothing is paid, and the line says it's waiting for sign-off.
- [x] The default model is `deepseek/deepseek-v4.1-flash` with low reasoning effort, and `MODEL_NAME` overrides it (`test_model_name`, updated).
- [x] An injected claim (CLM-1901 in a test store) still can't be paid over the limit (`test_an_agent_that_obeys_the_injection_still_cant_pay`).
- [x] `uv run -m agent CLM-1001` with a stub prints the claim's line (`test_command_line`).
- [x] `npm run check` is green.
- [x] Specification: `agent.md` (FR-AGT-02, -03, -04, -05, -09, -10 and the new lookup and failure requirements), `security.md` (SEC-04, the new verification case in place of VC-55), `docs/SPEC.md` (OOS-01 removed, BN-03 to include the manual), `docs/TECH_STACK.md` (the model). `docs/REVIEW.md` R-AGT-02, R-AGT-04 and the instructions path. `docs/STATUS.md`.

### Phase 3: one run works the queue

**Why now:** with a claim agent that fails safely, the queue agent only has to plan, hand out claims and keep its list. The rules for the cap, retries and missed claims live in our code, where tests can pin them down.

- **`work_queue(cap)`** in `agent/main.py`: counts the waiting claims, calls `start_run` with the cap (or that count, D-03) and the model, and builds the queue agent with the queue instructions and three tools: `list_claims`, `write_todos` (bound to the run) and `work_claim` (which enforces the cap). Its model-call limit follows D-14.
- **The missed-claims check** (D-08) after the queue agent ends, then `finish_run` with its final message as the summary. If the queue agent itself raises, the run finishes with a summary that says it stopped and why.
- **The command**: `uv run -m agent` works the whole queue and `uv run -m agent --cap 5` caps it. Both print each claim's line as it's worked, then the summary.

Success criteria, each with a scripted stub for the queue agent and one for the claim agent:

- [ ] **The to-do list is stored:** after the queue agent calls `write_todos`, `get_latest_run` shows the items and their statuses, and later calls replace them.
- [ ] **The cap:** with 4 claims waiting and a cap of 2, a third new claim is refused by `work_claim` with "The run's cap of 2 claims is reached". 2 claims are decided and 2 stay waiting.
- [ ] **A failed claim doesn't stop the run:** the claim agent raises on the first claim, and the run goes on to decide the next and finishes.
- [ ] **A failed claim is retried:** a claim fails once, goes back to waiting, and the queue agent works it again in the same run, where it's decided. With a cap of 1, the retry is allowed, since it doesn't take a new place.
- [ ] **A claim that fails twice is left for a handler:** its state is `left_for_handler`, and a further `work_claim` on it is refused.
- [ ] **The check for missed claims:** a queue agent that finishes while a claim within its cap is still waiting is reminded with that claim's id and works it. One that ignores two reminders finishes, and the summary and the console name the missed claim.
- [ ] **A run after one that stopped:** a claim left in progress is back in the queue with one failure before the new run starts.
- [ ] The run finishes with status `finished`, the queue agent's final message as its summary, and the summary printed.
- [ ] The queue agent's model-call limit is 20 plus 5 for each place, and hitting it ends the run with a summary that says so.
- [ ] `uv run -m agent --cap 5` and `uv run -m agent` parse, and a cap that isn't a positive whole number prints the usage and exits 2 (`test_command_line`).
- [ ] `npm run check` is green.
- [ ] Specification: `agent.md` (FR-AGT-08 rewritten, the run, cap, retry and missed-claims requirements, W-01, W-02, the edge cases), `claims.md` (W-07), `operations.md` (F-02 to F-05 and the new failure modes, OPS-02 and OPS-07). `docs/STATUS.md`, with the runbook.

### Phase 4: the dashboard shows the run and what the agent read

**Why now:** the backend and the agents produce everything the pages need, so the dashboard can show real data.

- **Queue page**: a "Current run" panel above the table, with the start time, the cap, the model and the status, the to-do list with a chip for each item's status, and the summary when the run has finished. "No run yet" before the first. It refreshes every 2 seconds, like the table.
- **Claim page**: a "What the agent read" panel that lists the `read` steps by document, number and title, each opening to the section's text. A claim that has failed shows how many times and the last reason. `StepList` labels a `read` step "Read".
- **Instructions page**: the queue agent's instructions and the claim agent's, in two sections, still read only.
- Styled to `docs/BRAND.md`, in light and dark mode.

Success criteria:

- [ ] Vitest: the run panel shows each to-do item with its status, the summary of a finished run, "No run yet" on a 404, and an error message when the run can't load.
- [ ] Vitest: the claim page lists the sections read, shows a failure count and reason, and shows the "Left for a handler" state. The instructions page shows both sets of instructions and no way to change them.
- [ ] Playwright: a run started through the API on the test backend, with its to-do list written and then updated, shows on the queue page, and the page follows each update.
- [ ] Playwright: `read` steps recorded through the API show in the claim page's "What the agent read" panel.
- [ ] Playwright: the run panel follows the brand in dark mode. Sign-off still works with the keyboard alone.
- [ ] In the browser: the queue page, a claim page and the instructions page look right with a stubbed run, in light and dark mode.
- [ ] `npm run check` is green, with the ESLint accessibility rules.
- [ ] Specification: `dashboard.md` (FR-UI-01, -02, -05 and the new panel requirements, W-03 to W-05, the verification cases). `docs/STATUS.md`.

### Phase 5: scoring counts every claim, and the documents describe the product

**Why now:** the product is built, so the documents can describe it as a whole, and scoring has to match clarification 2 before the live run is scored.

- **Scoring** (`scoring/score.py`): the headline covers every claim, manual ones included, against the same targets. The report still breaks the results down by difficulty. A claim left for a handler counts as undecided, so wrong.
- **The documents**: `docs/SPEC.md` (the business needs from this intent, the traceability matrix and the index), `governance.md` (Q-02, Q-04 and Q-14 settled, this change's approvals), `architecture.md` (the queue and claim agents, and ADRs for D-01, D-02, D-04, D-08 and D-10), `quality.md` (the acceptance criteria), `docs/TECH_STACK.md`, and `docs/architecture/high-level-architecture.md` with its diagram (R-DOC-03).

Success criteria:

- [ ] Scoring tests: a manual claim counts toward the headline (`test_manual_claims_dont_count_toward_the_targets` becomes a test that they do), and a claim left for a handler is scored as undecided.
- [ ] The report's headline line no longer says "without manual claims".
- [ ] Every requirement, workflow, edge case and verification case this change added or changed is in its area file, and the traceability matrix and the index in `docs/SPEC.md` match them (R-SCOPE-07).
- [ ] Every new operation, command and failure mode is in `docs/STATUS.md`, with the runbook (R-DOC-04).
- [ ] The architecture document and its diagram show the queue agent, the claim agent and the new operations.
- [ ] `npm run check` is green.

### Phase 6: the live trial and the scoring run

**Why last:** it costs money and needs everything else in place. It's the proof the intent asks for, and the review needs it (`docs/REVIEW.md` section 6.3, D-17).

- Reseed, start `npm run dev`, and run `uv run -m agent --cap 5` on the default model, watching the queue page in the browser.
- Then reseed and run `uv run -m agent` on the whole queue, and score it with `uv run -m scoring`.

Success criteria:

- [ ] The capped run works five claims on its own and finishes with a summary. The other 20 claims stay waiting.
- [ ] In the browser, the queue page's to-do list fills in and is ticked off as the run goes, and each worked claim's page shows its steps, including the sections the agent read.
- [ ] The full run leaves no claim in progress, and every approval over $1,000 is waiting for sign-off, with nothing paid on it.
- [ ] `uv run -m scoring` runs on the full run, and its headline is recorded against the targets, with the console output and the wall time, in `docs/STATUS.md` under "Last live run".
- [ ] If a target is missed, it's recorded and reported to the engineer. The instructions aren't tuned against `data/evals/`.
- [ ] `npm run check` is green, and the branch is ready for review.

## 6. Not in this plan

- A way to send a claim left for a handler back to the queue (clarification 1), and a handler workflow for referrals (Q-06).
- Several runs at once, or a run history beyond the latest run.
- Durable agent state, such as a checkpoint database. A stopped run is recovered by the next one (D-06).
- Limits on a payout above the amount claimed or the plan's maximum (Q-07), and refusing a section that isn't in the wording (Q-08).
- The held-out run, which still waits for the clarification of SEC-03 (Q-17).
- A record of time and tokens per claim (OBS-04).

## 7. Risks

| Risk | Effect | What the plan does |
| --- | --- | --- |
| The queue agent doesn't keep its to-do list current | The page shows a stale plan | The queue instructions ask for an update after each claim, and each `work_claim` line ends by reminding it. The claims' states on the page are always current |
| The queue agent skips or repeats claims | Claims missed, or extra work | The cap and the missed-claims check are in our code (D-03, D-08). The backend refuses a second start, decision or payment |
| The new model or the lookup lowers accuracy, now that manual claims count | Targets missed | Phase 6 measures it and reports it. The instructions follow the wording and the manual, never the answer key |
| OpenRouter's model id or reasoning setting differs from what's expected | The live run fails at the first call | Phase 6 checks it first on the capped trial, at little cost |
| A longer run of 25 claims takes longer than before | A slower live run | Each claim keeps its 25-call limit and timeouts. The wall time is recorded |

## 8. Evidence for the review

Per `docs/REVIEW.md` section 6, each phase's commit carries its own evidence, and the branch ends with:

- E-01: `npm run check` on the head commit.
- E-02: the tests named in each phase's criteria.
- E-03: a traceability table from this intent's needs to the requirements and tests, in `docs/SPEC.md` and the area files.
- E-04: this plan's criteria ticked, each with its evidence.
- E-05: `docs/STATUS.md` and the architecture document updated.
- Section 6.3: the capped trial and the scored full run from phase 6.
