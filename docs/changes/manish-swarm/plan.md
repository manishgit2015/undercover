# Plan: a swarm of claim agents and a scoreboard

| | |
| --- | --- |
| Change | `manish-swarm`, on the branch of the same name |
| Intent | `docs/changes/manish-swarm/intent.md`, from the head of claims operations with the IT team |
| Specification | `docs/SPEC.md`, and every area file in `docs/specs/`: `claims.md`, `agent.md`, `scoring.md`, `api.md`, `data.md`, `dashboard.md`, `security.md`, `quality.md`, `operations.md`, `architecture.md`, `governance.md` |
| Status | **Approved by the forward deployed engineer on December 27, 2026, as recommended:** decisions D-01 to D-14, and the protected paths, the reseed and the live runs in section 4. All six phases are built. For one criterion of phase 6, carrying on a claim after a kill, the engineer accepted a test in place of a second live try |
| Written | December 27, 2026 |

> **Sidenote, from the intent:** For consistency with the course, please read `labs/week2day4.ipynb` and build the dispatcher in the same style as the lab. Where the lab and this brief differ, follow the brief.

## 1. What this change builds

- **GPT-6 Luna by default**, with the tokens, cost and time of the agent's work recorded for every claim.
- **A dispatcher with no model**, which works the queue with up to N claim agents at once. It replaces the queue agent and its to-do list.
- **A start button on the queue page**, and a run panel that shows each claim, the cost, the time and a summary built from the records.
- **Evaluations** on copies of our two labelled sets, scored by the backend.
- **A Scoreboard page** that compares the evaluations and opens each one to its claims.
- **A tag in Langfuse** that finds a whole run's claims together.

The backend still enforces every rule. The rules in `docs/SPEC.md`, the claim agent's instructions and its tools stay as they are.

## 2. How it fits together

```text
dashboard ─> backend ─> agent's service :8002 ─> 202 at once, or 409 while a run is going
             (writes      │
              nothing     └─ in the background:
              first)         1. create the dispatch or evaluation, through the backend
                             2. run the dispatcher
                             3. finish the run, through the backend

The dispatcher (agent/dispatcher.py), a graph with no model and no saved progress:

  START ─> list_claims ─┬─ Send ─> work_claim ─┐
                        ├─ Send ─> work_claim ─┼─> END      max_concurrency = N
                        └─ Send ─> work_claim ─┘
                                     │  rate limit or timeout: wait, then carry on
                                     └─ still failing: error_handler leaves the claim
                                        in progress for the next dispatch

  work_claim ─> work(claim_id, run) in agent/main.py, the only touch point
             ─> the claim's own graph, on its own thread, with its own saver
```

**Differences from the lab, where the brief decides:** each claim keeps its own thread, so the results aren't collected in the graph's state. The summary and the scores come from the backend's records. Only rate limits and timeouts are retried by the `RetryPolicy`, not every error.

### New and changed records

| Table | Holds |
| --- | --- |
| `runs`, changed | The kind (dispatch or evaluation), N, the model, the reasoning effort, the set and whether it's only the `tiny` claims, the status, and when it started and ended. The cap and the written summary go |
| `run_claims` | The claims of each run, in order |
| `work` | One row for each piece of work on a claim: its run or none, its thread, when it started and how long it took |
| `model_calls` | One row for each model call: its piece of work, its tokens and its cost |
| `held_out_claims` | The held-out claims, out of the queue |
| `labels` | For each labelled claim: its set, the handler's decision and payout, and whether it's `tiny`. Nothing else from the answer key |
| `claims`, changed | A `run_id`, empty for the queue's claims and set on an evaluation's copy, and the claim it was copied from |
| `todos` | Dropped |

### New operations

| Who calls it | Operations |
| --- | --- |
| The dashboard | `start_dispatch`, `get_latest_dispatch`, `start_evaluation`, `list_evaluations`, `get_evaluation` |
| The agent's service | `create_dispatch`, `record_run_claims`, `create_evaluation`, `finish_run`, `stop_runs`, `start_work`, `record_model_call`, `finish_work` |

`start_run`, `get_latest_run` and `write_todos` go. The service gains `POST /dispatches` and `POST /evaluations`.

## 3. What I tested before planning

I ran throwaway scripts outside the repo. They called no model and changed nothing in the project. The one web lookup was OpenRouter's public price list.

| Finding | Result | Effect on the plan |
| --- | --- | --- |
| The worker's `error_handler`, on our pinned LangGraph 1.2.12 | With several claims at once, the handler runs, but the error is raised again when the dispatch ends. The brief says no error stops the dispatch | LangGraph has to move up (D-01) |
| Which LangGraph release fixes it | 1.2.17 still fails. 1.2.18, 1.2.20, 1.2.22, 1.2.25 and 1.3.x work. `langchain` 1.4.2 needs LangGraph below 1.3, and our 86 agent tests pass on 1.2.25 | 1.2.25, and `langchain` stays where it is |
| A claim that hits a rate limit twice, then succeeds | It carries on from its last saved step, on the same thread | The brief's design works |
| `max_concurrency` at 1, 3 and 25 | Never more than N workers at once, and N at the busiest | No extra limit needed |
| Trips to the database for one claim | A scripted claim with 6 model calls made 33 requests and 141 trips. `record_step` is more than half of them | See below, and D-02 |
| `langchain`'s `ModelRateLimitError` and `ModelTimeoutError` | Both exist in our version, and the OpenRouter client raises them for a 429 and a timeout | No new code to recognize them |
| The two labelled sets | 25 claims each, 5 of them `tiny`. The held-out claims use policies and customers we already store | Only the claims and labels need storing |

**The database is the limit at N=25.** `manish-durable` measured 146 ms for one trip to Supabase from this machine. 25 claims at 141 trips each, over 4 connections, is over two minutes of waiting, while a claim took about 46 seconds in the last live run. D-02 brings the trips down, but I expect claims at N=25 to be somewhat slower than at N=3. If they are, I'll report where the time goes, as the brief asks.

## 4. Decisions

Each has a recommendation, and the engineer approved every one on December 27, 2026. D-03 to D-06 matter most, because there the brief conflicts with our documents or leaves a choice open.

| ID | Decision | Recommendation | Alternatives and trade-offs |
| --- | --- | --- | --- |
| D-01 | LangGraph's version | **Add `langgraph>=1.2.18` to `pyproject.toml` and lock 1.2.25.** Our code imports it directly but it isn't listed today. The lockfile also moves LangGraph's own three packages and adds `meteorjson`, which the new version needs | Catch the last error inside the worker and stay on 1.2.12. It needs no upgrade, but it isn't the `error_handler` the IT team chose |
| D-02 | Fewer trips to the database | **Make the busiest writes one statement each**: `record_step`, `start_claim`'s update and the new cost and time records. The goal is at most 90 trips for the same claim, new records included | Leave it, and claims at N=25 spend much longer waiting. More connections would break the brief's limit of 4 |
| D-03 | The answer key in the backend | **Do as the brief says, and rewrite the rules that forbid it.** SEC-03, FR-DATA-01, FR-EVAL-02, AP-4, ADR-09, ADR-11 and `REVIEW.md`'s RB-03, R-SEC-01 and answer-key check all say the backend never reads `data/evals/`. The new rule: one file, `backend/evaluations.py`, reads it at seeding and is the only one to query the labels. Only `list_evaluations` and `get_evaluation` return anything from them. No claim operation, step, prompt or line of the agent's code does. Tests check each part | None that keeps the brief. It also settles Q-17, since the brief has the held-out claims worked as copies |
| D-04 | What happens to `scoring/` | **Keep `uv run -m scoring` and the latency check. Remove `build-held-out` and `--held-out`**, because an evaluation now does that job. The brief doesn't mention `scoring/`. The command still gives what the scoreboard doesn't: results by difficulty, the length of reasons, and our accepted targets with payouts right to the cent | Keep all of it, with two ways to run the held-out claims, one never approved. Or remove all of it, and lose the check against NFR-QUAL-01 |
| D-05 | "Rules 10 and 13" of `CODE_STANDARDS.md` | **Leave that file alone and update the agent's parts in `docs/TECH_STACK.md`**, from four to five. Our `CODE_STANDARDS.md` has six rules, and the parts are listed in `TECH_STACK.md` | You send me the text of rules 10 and 13, and I add them |
| D-06 | Two kinds of run at once | **The service and `uv run -m agent CLM-1001` share one lock**, the port the command already holds. The command is refused while a dispatch or evaluation runs, and a start is refused while the command works. Otherwise both could carry on the same claim. Paying a signed-off claim needs no lock, so it works at any time | Only refuse a second start from the dashboard, as the brief says, and leave the overlap with the command |
| D-07 | Waits for rate limits | **4 tries for a claim, waiting about 10, 20 and 40 seconds between them.** This is on top of the 3 quick tries each model call has today | Longer waits suit free models better, but hold a place in the swarm |
| D-08 | The second try of a failed claim | **Straight away, in the same worker.** It's the simplest, and it doesn't wait for the slowest claim | A second round after every claim has had its first. That gives a passing fault time to clear, but adds a step to the graph and time to the run |
| D-09 | The order of a dispatch | **One list of claims in progress and waiting, by the date submitted, then by claim id.** The brief says oldest submitted first. This replaces id order (A-01, Q-04) | Claims in progress first, then waiting ones |
| D-10 | Agent time | **The time from picking a claim up to putting it down, added up over every try.** It leaves out the wait for a sign-off and the waits between tries. It's saved with each model call too, so a killed run loses only the time since the last one | Save it only at the end. Simpler, but a killed run would show no time |
| D-11 | Cost | **Store it exactly as OpenRouter reports it, and show four decimals**, such as $0.0041, because a claim costs less than a cent. Payouts stay to the cent. A reply with no cost shows as "not reported". A call that times out isn't reported, so it can't be counted | Show whole cents, and most claims would read $0.00 |
| D-12 | The ids of copies | **The claim's id and the evaluation's number, such as `CLM-1001-8`.** It's easy to trace, and doesn't tell the model that it's being tested. The command refuses to work a copy | An `EVAL-` prefix. Clearer to people, but the model sees it |
| D-13 | An evaluation that stopped | **Show it as stopped, with its claims but no measures.** Every claim it never reached would count as a referral, so its scores would mislead | Show the measures over the claims it finished, which aren't comparable with the others |
| D-14 | Checks that need tools I can't reach | **Use the app's built-in browser in place of the Playwright MCP server, and a query every 5 seconds in place of the Supabase one**, if they still don't connect, and record that. `manish-durable` did the same | Wait until both connect (see below) |

### Approved with this plan

- **Protected paths:** `docs/SPEC.md` and `docs/specs/`; `docs/REVIEW.md` (D-03, and its rules about the queue agent and the scoring run); `backend/instructions/queue.md`, removed as the brief asks; `pyproject.toml` and `uv.lock` (D-01). `package.json`, `data/` and `claim.md` don't change.
- **Reseeding Supabase once** before the live runs. It clears every decision, payment, sign-off and step there now.
- **The live runs in phase 6**, and nothing beyond them: a dispatch at N=3 stopped partway, a dispatch at N=25, an evaluation of the evaluation set at N=25, and one of the held-out set's five `tiny` claims at N=5. That's about 55 claims. At today's price and the last run's 29,400 tokens a claim, I expect well under $1.

### What I need from you before phase 6

- **The Supabase MCP server:** run `/mcp`, choose `supabase`, then Authenticate.
- **The Playwright MCP server** still fails to start ("Connection closed").

If either stays unavailable, D-14 applies.

## 5. Phases

Each phase leaves the product working, updates the specification and `STATUS.md`, passes `npm run check`, and is committed.

### Phase 1: the default model, and cost and time

**Builds:** Luna as the default; the `work` and `model_calls` tables and their three operations; the claim graph's `agent` node recording each call; and the single-statement writes (D-02).

**Why first:** the brief asks for it, and every later screen shows these numbers.

- [x] With no `MODEL_NAME`, the agent builds `openai/gpt-6-luna` at low effort. With one, it sets no effort, and the run records "none"
- [x] A stub reply with known tokens and cost is recorded to the full precision OpenRouter gives, with its claim. A reply with no cost is recorded as not reported
- [x] A claim that fails and is tried again keeps the cost and time of both tries
- [x] A claim held for sign-off and paid later leaves the wait out of its time. The test uses a clock it controls, with no sleeps
- [x] A claim killed partway keeps the cost and time up to its last model call
- [x] The scripted claim from section 3 makes at most 90 trips to the database, counted by a test. It makes 55. The 141 in section 3 was too high: it included 33 checks that only the test harness makes, one for each request. Counted properly, it was 109, and the test's limit is now 60
- [x] A step recorded on an unknown claim still gets 404, and on a claim not started 409
- [x] Specification: `agent.md`, `api.md`, `data.md`, `operations.md` (closing OBS-04) and BN-22

### Phase 2: the dispatcher in place of the queue agent

**Builds:** LangGraph 1.2.25; `agent/dispatcher.py`; the one harness function it calls; a saver for each claim run on a shared pool of 4; the new run records; the service's `POST /dispatches`; tags in Langfuse; and the run panel showing claims in place of the to-do list. **Removes:** the queue agent, its middleware, `queue.md`, the to-do list with its table and tests, `--cap`, and `uv run -m agent` without a claim id.

**Why:** starting from the dashboard and evaluations both need it.

- [x] With 12 stub claims at N=3, never more than 3 are worked at once, and 3 are at the busiest
- [x] A claim that hits a rate limit carries on, on the same thread, with no failure counted and one decision. A timeout does the same
- [x] When the tries run out, the claim stays in progress, the other claims finish, and the dispatch ends normally. This test fails on LangGraph 1.2.12, as I checked by running the dispatcher's tests on it
- [x] Any other error sends the claim back, and the same dispatch tries it once more. A second failure leaves it for a handler
- [x] A dispatch works claims in progress and waiting ones, oldest submitted first, and skips one the service is already paying after a sign-off
- [x] A dispatch killed partway is finished by the next one: same threads, no claim decided or paid twice
- [x] The summary matches the records: approved, declined, referred, each payout waiting for sign-off, and each claim left for a handler or in progress
- [x] Two claim runs get two savers on one pool of at most 4 connections, and a run that finds the pool busy waits. The tests check the savers and the pool's settings, 4 connections and a 120-second wait. The waiting itself is `psycopg`'s, and phase 6 tries it on Supabase
- [x] Each claim keeps its own session in Langfuse, and its trace has its run's tag, such as `dispatch-7`
- [x] Seeding a database that still has the old to-do table drops it. Checked on SQLite in a test, and on Supabase in phase 6
- [x] `git grep -n -i "queue agent\|write_todos\|queue\.md" -- backend agent dashboard/src e2e` prints nothing
- [x] `uv run -m agent` prints its usage and exits 2, and `uv run -m agent CLM-1001` still works one claim
- [x] Specification: `agent.md`, `claims.md`, `api.md`, `data.md`, `dashboard.md`, `architecture.md`, `security.md`, BN-11, BN-17 to BN-19, BN-21 and BN-26. `TECH_STACK.md`

### Phase 3: starting a dispatch from the dashboard

**Builds:** `backend/agent_service.py`, which holds every call to the service; `start_dispatch`; the form on the queue page, with N from 1 to 25 and 3 to start with; the shared lock (D-06); marking old runs as stopped when the service starts; and a clean Ctrl+C during a run.

- [x] Starting a dispatch reaches the service with N, and the backend writes nothing first
- [x] A second start, of either kind, gets 409 with a reason the page shows. So does a start while the command is working, and the command while a run is going
- [x] With the service down, the start gets 503, and the page says the agent's service isn't running
- [x] N of 0, 26 or missing gets 422
- [x] When the service starts, a run still marked as running becomes stopped, before a new start is accepted
- [x] The run panel shows each claim with where it stands, the cost and the time, then the summary
- [x] End to end: starting a dispatch on the page reaches the stand-in for the service with N
- [x] The form works from the keyboard and passes the accessibility rules
- [x] On Windows, Ctrl+C during a dispatch with a slow stub model ends all three servers within 5 seconds, with no process left on port 8002. It took 2.8 seconds, with 3 model calls waiting, and none of the 22 processes started was left
- [x] Specification: `api.md`, `dashboard.md`, `agent.md`, `architecture.md`, `security.md`, `operations.md`. OOS-05 comes into scope

### Phase 4: evaluations

**Builds:** `backend/evaluations.py`, with the labels, the copies and the measures; the seeding of the held-out claims and the labels; `create_evaluation`, `start_evaluation`, `list_evaluations` and `get_evaluation`; the service's `POST /evaluations`; and the changes to `scoring/` (D-04).

**Why before the page:** the measures can be checked by hand before anything draws them.

- [x] An evaluation leaves the queue's list, its counts and every queue claim exactly as they were
- [x] A copy has its new id in its record too. It never appears in the queue or the unfinished claims, and no dispatch works it
- [x] A copy's sign-off is refused with 409, and a held copy still can't be paid
- [x] When a copy ends, held ones included, its saved progress is gone
- [x] A copy that keeps hitting rate limits counts as a referral, and the evaluation still finishes
- [x] Each measure matches one worked out by hand on made-up claims and labels: every kind of mistake, a payout $1.00 off (right) and $1.01 off (wrong), and an undecided claim
- [x] `tiny` works exactly five claims, in either set
- [x] `get_claim`, `list_steps` and every other claim operation on a copy hold nothing from the labels, and neither does any prompt the stub model saw
- [x] No file of the agent's code names the labels, the evaluation results or `data/evals/`, and in the backend only `evaluations.py` does
- [x] Two evaluations keep their costs and times apart, and apart from a dispatch's
- [x] A reseed empties the scoreboard. A reseed during a run gives no 500
- [x] Specification: `scoring.md`, `security.md`, `data.md`, `claims.md`, `api.md`, `quality.md`, `governance.md`, BN-14 and BN-16. `REVIEW.md`

### Phase 5: the Scoreboard page

**Builds:** the Scoreboard page with its start form and its list; a page for each evaluation; and the claim page without a sign-off form for a copy.

- [x] The list shows the newest first, with the set, N, model, effort, status and every measure in the brief
- [x] A handler starts an evaluation with a set, whole or `tiny`, and N, and sees a refusal or a stopped service explained
- [x] An evaluation opens to its claims, with the handler's decision and payout beside the agent's, its reason, cost and time. Misses are marked by a word as well as a color, and each claim links to its page
- [x] A stopped evaluation says so, and shows no measures
- [x] A held copy's page has no sign-off form and says that it's an evaluation's copy
- [x] End to end, in `e2e/run.spec.ts`: a start reaches the stand-in with the set and N, and the scoreboard shows an evaluation that the test plays out through the API
- [x] Both pages follow `BRAND.md` in light and dark mode, checked in the browser
- [x] Specification: `dashboard.md`

### Phase 6: live runs and documents

**Builds:** nothing new, apart from fixes to what the live runs find. The order below needs one reseed and no other run. The record of the runs is in `live-run.md`.

- [x] `npm run check` exits 0 with `.env` moved away, then restored
- [x] `npm run seed` on Supabase, which drops the old to-do table
- [x] A dispatch at N=3 is killed after several claims have finished, by stopping every process on port 8002 with PowerShell. `npm run dev` stops the others and starts again cleanly
- [x] A dispatch at N=25 carries on the claims left in progress on the same threads, and starts the rest together. It takes well under the sum of its claims' times. **Two of the three did.** The third was failed by mistake, which is fixed and tested. The engineer accepted that test on December 27, 2026, in place of another live kill
- [x] Time per claim at N=25 against N=3, for claims worked from the start. If it's slower, a breakdown of where the time goes. 23 seconds at N=3 and 36 at N=25, where 12 were worked at once. The difference is waiting for the backend
- [x] No claim fails for want of a connection, and at most 12 `postgres` connections show during the dispatch. At most 9. The evaluation at N=25 then did fail for want of one, and finished cleanly once that was fixed
- [x] Held claims wait, and a sign-off is paid within 5 seconds. 3.8 seconds
- [x] `uv run -m scoring` on the finished queue, against NFR-QUAL-01. It costs nothing, and `REVIEW.md` asks for a scored run when the model changes. **It missed every target:** decision 88%, payout 84%, and one declined claim approved
- [x] The evaluation set at N=25 and the held-out set's five `tiny` claims at N=5 appear on the scoreboard with every measure, and the queue's counts don't change. The first at N=25 was spoiled by a stall in the backend. The engineer approved another once that was fixed, and an evaluation of all 25 held-out claims, and both did
- [x] Langfuse's API finds the N=25 dispatch's claims by its tag
- [x] `docs/SPEC.md`, the area files, `TECH_STACK.md`, `PROCESS.md`, `STATUS.md` with its runbook, and the architecture document with its diagram describe the product as it is. No document names a claim the agent got wrong, or a handler's decision
- [x] The review agent reviews the branch, and `docs/IMPROVE.md` is followed before the last review. The review of `fa74ab5` on December 27, 2026 found no fault left open in the code. Its verdict was Blocked, on three decisions that waited for people. The engineer has since approved the record of the live runs and the changes to the specification made after the first review. The engineer reported that the head of claims operations accepted the missed scores, which isn't recorded in their own words yet. The two reviews since then led to EC-35, more tests and corrections to the documents

## 6. Risks

| Risk | What the plan does |
| --- | --- |
| Luna misses a target. It has never worked our whole queue | I report the scores and change nothing. The instructions stay as they are, and accepting a shortfall is for the head of claims operations (RB-14) |
| Claims slow down at N=25 because of the database | D-02 cuts the trips, a test holds the number down, and phase 6 measures the rest |
| The answer key reaches the agent, now that the backend holds it | One file, only three fields and a tag stored, and tests of every claim operation and prompt (D-03) |
| Whoever checks the Scoreboard sees the misses, and that includes me | Scores go in `docs/` as totals only, as `AGENTS.md` says |
| `npm run dev` restarts the service when a file in `agent/` changes, which stops a run | The run shows as stopped, and the next dispatch finishes its claims. It goes in the runbook |
| OpenRouter reports a rate limit in a form LangChain doesn't recognize | The claim counts as failed and is tried once more, so it isn't lost. I watch for it in the live runs |
| The held-out set is only partly measured | The brief's runs cover five of its claims. The engineer approved an evaluation of all 25 on December 27, 2026, and `quality.md` has the result |

## 7. Improvements to the harness

From `docs/IMPROVE.md`, after the first review. The engineer approved these words on December 27, 2026, and all are made.

| Where | Proposed words | Why |
| --- | --- | --- |
| `docs/REVIEW.md`, R-SEC-04 | Add: "A value the model writes is untrusted too. A tool that puts one in a path, a query or a command is tested with values that try to lead elsewhere." | The review's most serious finding. No rule asked for such a test |
| `docs/REVIEW.md`, R-RULE-05 | Add: "An operation that inserts rows is tested with the same request sent twice, and with two at once." | A 500 on a repeated write was found in `manish-durable` too |
| `docs/REVIEW.md`, R-CODE-03 | Add: "Every process that prints a claim's or an error's words prints them in UTF-8." | The command had this fault first, then the service |
| `docs/REVIEW.md`, R-SEC-01 | Change "return anything from the labels" to "return the handlers' decisions or anything worked out from them" | `create_evaluation` returns which claims are in a set. `security.md` now says the same |
| `AGENTS.md`, "The builds" | Change to: "A dispatch, started on the queue page, works every waiting claim, and `uv run -m agent CLM-1001` works one claim." | The command without a claim now prints its usage and exits |
| `AGENTS.md`, the table of changes | Add `manish-swarm`: "A dispatcher with a swarm of claim agents, their cost and time, and evaluations on a scoreboard" | It lists every other change |
