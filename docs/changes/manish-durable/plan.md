# Plan: approvals that wait, and work that survives a restart

| | |
| --- | --- |
| Change | `manish-durable`, on the branch of the same name |
| Intent | `docs/changes/manish-durable/intent.md`, from the head of claims operations with the IT team |
| Specification | `docs/SPEC.md`, and the area files it touches: `claims.md`, `agent.md`, `api.md`, `data.md`, `dashboard.md`, `security.md`, `quality.md`, `operations.md`, `architecture.md`, `governance.md` |
| Status | **Approved by the forward deployed engineer on December 25, 2026, as recommended:** decisions D-01 to D-19, the changes to the protected paths and the new connections in section 4, and the live runs in phase 6, including one full, scored run (D-03). Built, all six phases, on the same day. Reviewed on December 26, 2026, and its findings answered that day (section 9). The engineer approved D-21 that day. The engineer approved the changes to the specification made after the first review that day too. The engineer also accepted `live-run.md` as the record of the live run and its score. The engineer accepted D-22 for now, also that day. The engineer decided to leave the old text in the git history (F-14). The engineer also approved the runbook's line for F-24, and three improvements to the harness (section 9) |
| Written | December 25, 2026 |

> **Sidenote, from the intent:** For consistency with the course, please read `labs/week2day3.ipynb` and build the solution in the same style as the lab. Where the lab and this brief differ, follow the brief.

## 1. What this change builds

- **The payout rules** in the backend, and a `calculate_payout` tool for the claim agent.
- **A Langfuse trace** of the agent's work on each claim, with all of a claim's work in one session.
- **UnderCover's records on Supabase**, with SQLite kept for the tests.
- **A claim agent that waits and carries on.** It becomes a LangGraph graph that saves its progress after every step. It pauses for a sign-off, and a stopped claim continues from its last step.
- **A small agent service** on port 8002. The backend calls it after a sign-off, and it pays the claim.
- **Repeats that count as done**, so a step that runs twice never decides or pays twice.

The backend still enforces every rule. BN-01 to BN-22 stay as they are. The new needs are added after them.

## 2. How it fits together

```text
npm run dev
  ├─ backend   :8000   SQLAlchemy Core ──> Supabase, schema undercover
  ├─ agent     :8002   the service: resumes a signed-off claim
  └─ dashboard :5173

uv run -m agent [--cap N]
  ├─ 1. carry on with each unfinished claim (stopped, or signed off meanwhile)
  └─ 2. the queue agent (create_agent, as today) works the waiting claims

The claim agent's graph, saved after every step:

  START ─> agent ─> tools ─┬─> agent      no decision yet
                           ├─> END        declined or referred
                           ├─> pay ─> END approved, no sign-off needed
                           └─> sign_off ─> pay ─> END
                               interrupt()

A sign-off:
  dashboard ─> backend saves who and when, claim goes to in progress
            ─> (after the save) POST :8002/claims/CLM-1003/resume, answered at once
            ─> the service resumes the thread ─> pay_claim ─> decided and paid
```

`agent` calls the model and `tools` runs what it asked for, as in the lab. After `record_decision` succeeds, the graph takes its next step from the claim's state in the backend's reply. It never compares the payout with the limit.

**Differences from the lab, where the brief decides:** the agent records its decision with the `record_decision` tool, so there's no `decide` node. The thread id is new for each attempt, not the claim id, because a claim that fails must start afresh. Payments stay in the backend, and the graph has no SQL.

## 3. What I tested before planning

I ran throwaway scripts outside the repo, and read-only queries on your Supabase database. These results shaped the design:

| Finding | Result | Effect on the plan |
| --- | --- | --- |
| When a request's database work is committed | Today it's committed **after** the response is sent and after any background task | The agent would be told of a sign-off that isn't saved yet. The database dependency becomes `scope="function"`, which commits first (D-09) |
| Speed of Supabase from this machine | 146 ms for a round trip. A read takes 422 ms in a transaction and 141 ms in autocommit. A new connection takes about 1 second | Reads use autocommit. The 200 ms latency target can't hold for every request on Supabase (D-14) |
| Ctrl-C while a claim is being worked | The interrupt was sent at 1.5 s, but the 6-second tool ran to its end first | The command must exit at once on Ctrl-C, which is safe once every step is saved (D-08) |
| Resuming a thread stopped *before* its pause | It reaches the pause and stops again, ignoring the handler's answer | Carrying on checks where the thread is before it resumes (D-07) |
| The claim graph inside the queue agent's tool | It keeps its own checkpoints, and its pause doesn't stop the queue agent | No workaround needed |
| `load_dotenv` when `agent.main` is imported | It puts `.env` in the environment of the tests too, which would now include `DATABASE_URL` | Moved to the command's entry point, so tests can never reach Supabase or Langfuse (D-04) |
| `DATABASE_URL` | Connects through the session pooler with TLS. Only the lab's `lab` schema exists, with no `undercover` schema yet | Nothing to migrate. We never touch `lab` |

## 4. Decisions

Each decision has a recommendation. The engineer approved every recommendation on December 25, 2026, including D-02 and D-03, where the intent could be read two ways or conflicted with another document.

| ID | Decision | Recommendation | Alternatives and trade-offs |
| --- | --- | --- | --- |
| D-01 | The intent's file name | **Rename `intend.md` to `intent.md`**, with its text unchanged. Done with the approval. `AGENTS.md`, `REVIEW.md` and the review agent all look for `intent.md` | Leave it, and the review agent may report the intent as missing |
| D-02 | What "a queue run that was stopped is finished by the next run" means | **The next run finishes its work.** It carries on with the stopped claim, then works the claims still waiting, as a new run with its own to-do list. The old run is marked `stopped`, as today | Reopen the same run, with its to-do list and what's left of its cap. That means storing which claims each run started and saving the queue agent's own state, which the intent doesn't ask for |
| D-03 | A full scoring run | **Approve one full, scored run** at the end of phase 6. `REVIEW.md` RB-14 blocks a merge that changes the instructions without a scoring run. The intent caps live runs at five claims, which can't be scored against the targets. DeepSeek has also never had a full scored run: the last one was cut off. At the trial's pace of 634 seconds for 5 claims, 25 claims take about 53 minutes | Keep to five claims, and waive RB-14 in writing. The payout tool's effect on accuracy then stays unmeasured |
| D-04 | Where settings come from | **`npm run dev` and a new `npm run seed` pass `.env`** with `uv run --env-file .env`. `uv run -m agent` loads `.env` itself. An empty `DATABASE_URL` counts as not set. The tests remove `DATABASE_URL`, `UNDERCOVER_AGENT` and the Langfuse keys, even if your shell has them. `uv run -m backend.seed` alone still seeds SQLite | Load `.env` in the backend. Simpler, but the tests would then depend on what's in `.env` |
| D-05 | The database code | **SQLAlchemy Core tables and queries in `backend/database.py`**, written once. The `claim_view` view becomes a query. Money columns are double precision, because `REAL` on Postgres keeps only about 7 digits. Instead of SQLite's `INSERT OR IGNORE`, a payment locks the claim's row with an update, then checks and inserts | A Postgres and a SQLite version of each statement. The intent asks for one |
| D-06 | Reseeding | **Read and check `data/` first, then drop and create our tables, and empty the checkpointer's tables**, in one transaction on Postgres. The checkpointer's tables aren't dropped, so a running agent service keeps working. This also closes gap F-09 on Postgres, and for a malformed record on SQLite | Drop the whole schema. Simpler, but it breaks a running agent until it restarts |
| D-07 | Finding what to carry on with | **A new read operation, `list_unfinished_claims`**: claims in progress, and approvals decided but not paid. The second group matters: an agent stopped between deciding and paying leaves a claim that already shows as `decided`. For each one, the agent looks at the saved thread. It starts from the beginning if nothing was saved, resumes a pause that has been signed off, and otherwise continues from the last step | Look only for `in_progress`. Those approvals would never be paid. Or keep an approval `in_progress` until it's paid, which changes FR-LC-06 |
| D-08 | What counts as stopped | **A crash, a kill or Ctrl-C** is a stop: no failure is counted and the thread is kept. **An exception** is a failure, as today: the claim starts afresh on a new thread, or is left for a handler the second time. An error after the decision never fails the claim, and the next run carries on with the payment. `start_run` no longer fails claims in progress. `fail_claim` and `return_claim` refuse a claim that has a decision, so it can't be decided again | Count each stop as a failure, as today. The intent rules that out |
| D-09 | Telling the agent about a sign-off | **A FastAPI background task that runs after the commit**, to `UNDERCOVER_AGENT` or `http://127.0.0.1:8002`, with a 5-second timeout. If the agent can't be reached, it logs a warning and the sign-off stands | Call it inside the request. The handler would wait, and an agent that's down would look like a failed sign-off |
| D-10 | The agent's service | **Two operations, on `127.0.0.1:8002` only:** `health`, and `POST /claims/{claim_id}/resume`, which answers 202 at once. One worker thread takes claims in turn. It reads the claim from the backend and acts only when the claim is signed off and unpaid, so a stray call can't restart work or pay a held claim. On startup it also picks up claims signed off while it was away, which needs no model calls | Pass the handler's name in the call. The agent would then trust whoever calls it |
| D-11 | What counts as a repeat | **A decision with the same kind, payout, section and reason**, and **a payment of the same amount**, return 200 with the claim. Anything else on a decided or paid claim gets 409. `pay_claim` now returns the claim instead of the payment. A held claim still refuses every payment with 403 | Ignore the section and reason when comparing. A model that changed its reasons would be told they were recorded when they weren't |
| D-12 | The sign-off record | **A `sign_offs` table, one row per claim**, with the handler's name and the time. `Claim` gains `sign_off`, and `Payment` gains `signed_off_at` | Columns on `payments`. The payment doesn't exist yet when the handler signs off |
| D-13 | Connections | **4 for the backend, 2 for the service and 2 for a run: 8 at most.** The intent allows 4 each, which would reach the limit of 12 with nothing to spare. My check found 2 `postgres` connections, my own included, before any of ours exist | 4 in each |
| D-14 | Speed on Supabase | **Keep the 200 ms target (NFR-PERF-02) for SQLite, and record what Supabase gives.** Reads use autocommit, and connections are recycled after 4 minutes rather than tested before each use, which would add a round trip. The intent's target of 5 seconds from sign-off to paid still applies and is measured in phase 6. It's the tightest criterion: I estimate 2 to 3 seconds to pay, plus up to 2 for the page to refresh | Move the Supabase project to a closer region, if yours isn't the closest. That would help every request |
| D-15 | The payout operation | **`calculate_payout`, at `POST /api/claims/{claim_id}/payout`**, which uses the claim's own policy and changes nothing. The tool is bound to its claim, like the others (SEC-05). The sign-off limit and the meal allowance come from `company.json`, and the plan limits from `plans.json`, all stored at seed time. The $100 for cash and $350 for a hotel night stay in code, with the section each comes from, because no data file holds them | Take a policy id, as the lab does. The model could then name another customer's policy |
| D-16 | Recording steps | **Each node records its steps before it finishes**, so none is lost. After a hard kill, the last step can appear twice on the claim page. Decisions and payments can't | Record after the save. A stop in between would lose a step from the audit trail |
| D-17 | Tracing | **Langfuse's `CallbackHandler`, only when its keys are set**, with the session `CLM-1003-<thread id>`. The work before and after a pause makes two traces in one session. Traces are sent at the end of each piece of work, after the payment. A claim that fails gets a new session with its new thread | Require the keys. `npm run check` must pass without them |
| D-18 | Claim data leaving this machine | **Accept for the course, because every record is invented**, and add it to Q-13. Supabase will hold every record, contact details included, and Langfuse will hold claim stories, documents and policies. The database connection requires TLS. The `undercover` schema isn't one Supabase's web API serves by default, which phase 3 checks | Leave names out of the traces. They would then be harder to compare with the claim |
| D-19 | "The three parts in `docs/CODE_STANDARDS.md`" | **Describe the agent's four parts in `docs/TECH_STACK.md`.** Our `CODE_STANDARDS.md` no longer lists three parts, and it's yours to change | You add the list to `CODE_STANDARDS.md` |

### Approval for protected paths and spending

Approved with this plan:

- `pyproject.toml` and `uv.lock`: add `sqlalchemy`, already locked at the version the `server` group uses, and `psycopg`'s `pool` extra, already installed.
- `package.json`: the `dev` scripts and a `seed` script.
- `backend/instructions/claim.md`: the payout tool added, and paying removed (phases 1 and 4).
- `docs/SPEC.md` and `docs/specs/`: in each phase, as listed below.
- `docs/REVIEW.md`: R-RULE-01, R-RULE-02, R-RULE-05, R-AGT-01, R-AGT-03 and section 6.2's concurrency evidence, which describe sign-off paying, the losing request always getting 409, and the agent having no database.
- New outbound connections to Supabase and Langfuse, and a new local port, 8002 (RB-12).
- The live runs in phase 6: two runs capped at five claims, one run stopped on purpose, and one full, scored run (D-03).

Approved later:

- December 25, 2026: `package-lock.json`, changed by `npm audit fix` for a new high-severity advisory on `parse5` (GHSA-wp8c-jm64-5g84).
- December 26, 2026: fixing every finding of the review, with the changes to `docs/SPEC.md` and `docs/specs/` that the fixes need (section 9). D-22 leaves part of a finding as it is, so it needed the engineer's own approval, below.
- December 26, 2026: D-21, keeping one save when only the payment of a signed-off claim is left, where the intent asks for a save after every step.
- December 26, 2026: the changes to `docs/SPEC.md` and `docs/specs/` made after the first review, for F-12 to F-22 (section 9).
- December 26, 2026: D-22, accepted for now: a line of several items can hide one over the limit.
- December 26, 2026: F-14, leaving the handlers' decisions in earlier commits.
- December 26, 2026: the runbook's line for F-24, and the three improvements to the harness (section 9).
- December 26, 2026: `live-run.md`, accepted as the record of the full live run and its score.

### What I need from you before phase 6

- **Supabase's MCP server** needs you to sign in: run `/mcp`, choose `supabase`, then Authenticate.
- **The Playwright MCP server** fails to connect in this session ("Connection closed"). If it still does, I'd sign off with the app's built-in browser instead, and say so in `STATUS.md`.

## 5. Phases

Each phase leaves the product working, updates the specification and `STATUS.md`, passes `npm run check`, and is committed.

### Phase 1: the payout rules

**Builds:** `backend/payout.py`, ported from `labs/week2day1_payout.py`; the plans and the meal allowance in the store; the `calculate_payout` operation and tool; and the line in `claim.md` that tells the agent to use it.

**Why first:** the intent asks for it, it stands alone, and it's the change that most affects accuracy.

- [x] Tests cover each rule against amounts worked out by hand from the wording and the manual: per-item limits, Electronics Plus, cash, hotel nights and rooms, meals without receipts, what others have paid, the deductible, the benefit maximum, the trip cost cap, and nothing left to pay
- [x] The lab's example, a suitcase and three T-shirts on Economy with $100 paid by the airline, gives the same payout as the lab's own function
- [x] Changing `payout_approval_limit` and reseeding changes `needs_sign_off`, and no limit for sign-off is in code
- [x] A calculation leaves the claim unchanged. An unknown claim gets 404, and a negative amount or an unknown benefit gets 422
- [x] The tool has the operation's name and takes no claim or policy id
- [x] Specification: `api.md`, `data.md`, `agent.md` and `claims.md`. This also corrects two rows in `api.md` that are already out of date, `get_instructions` and `record_step`

### Phase 2: tracing in Langfuse

**Builds:** the callback handler and the session name on each claim's work, and loading `.env` moved out of `agent/main.py` (D-04).

- [x] With no Langfuse keys, the agent runs as before and creates no Langfuse client
- [x] With keys and a stand-in handler, a stub run passes it `CLM-1001-<thread id>` as the session. Nothing is sent over the network
- [x] Importing any module in `agent/` leaves the environment unchanged, and a test proves it
- [x] The API keys don't appear in what the handler receives
- [x] Specification: `operations.md` (observability), `security.md` (privacy), `architecture.md` (integration and an ADR) and `governance.md` (Q-13)

### Phase 3: our records on Supabase

**Builds:** `backend/database.py` on SQLAlchemy Core, `backend/main.py`'s queries moved to it, commit before the response, `npm run seed`, and seeding an empty database on startup.

**Why before the graph:** the graph's checkpoints go in the same schema, and later phases build on these queries.

- [x] Every existing backend, scoring and race test passes on SQLite, and any assertion that changes is listed here with its reason. None changed: only the fixtures that seed a store now pass it an engine
- [x] The tables compile for Postgres in a test with no network, with double precision money columns
- [x] A test proves that a request's change is saved before its background task runs
- [x] The tests pass with `DATABASE_URL` set in the shell to an address that doesn't exist, which proves they never use it
- [x] `npm run seed` prints 25 claims, 50 policies, 49 customers and 3 handlers on Supabase, twice in a row, and the second time with `npm run dev` running
- [x] On Supabase, the tables are in `undercover`, `lab` is unchanged, and Supabase's web API doesn't serve `undercover`
- [x] A seed file with a missing field leaves the old records in place, on both databases
- [x] The queue, a claim and a sign-off work in the browser on Supabase, and `uv run -m scoring.latency` is recorded for both databases
- [x] Specification: `data.md`, `architecture.md` (ADR-02 replaced), `operations.md` (F-08, F-09 and running it), `quality.md` and `security.md`

### Phase 4: the claim agent as a graph that carries on

**Builds:** `agent/graph.py` with the state, nodes and edges; the Postgres checkpointer with `durability="sync"`; the `pay` node in place of the `pay_claim` tool; repeats counting as done; `list_unfinished_claims`; and carrying on at the start of a run and with `uv run -m agent CLM-1001`. A sign-off still pays, as today, until phase 5.

The graph does what the middleware did: at most 30 model calls, counted in the saved state so a restart doesn't reset them, two retries of a failed model call, every step recorded, and refusals returned to the model.

The tests use an in-memory checkpointer. They stop the agent with an exception that ordinary error handling doesn't catch, then build a new graph on the same saved state, as a restart would.

- [x] A claim stopped after its first steps carries on: the same thread, the failures unchanged, one decision, and no model call repeated for steps already saved
- [x] A claim stopped after its decision is saved in the backend but before the graph saves it carries on with one decision, and is paid once
- [x] An approval stopped between deciding and paying, which shows as `decided`, is paid by the next run
- [x] A claim stopped before anything was saved starts from the beginning on the same thread
- [x] A claim that fails with an error starts afresh on a new thread, with one failure. The second failure leaves it for a handler
- [x] A repeated decision or payment returns 200 with the claim, and the store holds one of each. A different one gets 409. Two at once record one, checked by forcing the interleaving
- [x] `fail_claim` and `return_claim` refuse a claim that has a decision
- [x] A looping model is stopped at 30 calls, including one that was stopped and carried on halfway
- [x] A claim carried on takes no place under the cap, and its line is printed. A run with only unfinished claims works them and finishes
- [x] The claim agent has no `pay_claim` tool, and `claim.md` doesn't mention paying
- [x] Ctrl-C stops `uv run -m agent` within 2 seconds
- [x] Specification: `agent.md`, `claims.md`, `api.md`, `architecture.md` (AP-2, ADRs), `operations.md` (F-03 and F-05), `security.md` and `REVIEW.md`

### Phase 5: a sign-off picks the claim back up

**Builds:** the `sign_offs` table; `sign_off_claim`, which now records the sign-off and moves the claim to `in_progress` without paying; the `sign_off` node's resume; `agent/service.py`; the call from the backend; `npm run dev` with three parts; and the dashboard's new wording.

On the claim page, a claim signed off but not yet paid says "Signed off by Dana Whitfield at 3:04 PM. The agent is paying the claim." Once it's paid, it shows the payment with the handler and the time.

- [x] A held claim pauses. After a sign-off it resumes, pays once and is `decided`, with no model call after the sign-off
- [x] The payment holds the handler's name and the time of the sign-off, not of the payment
- [x] Before the sign-off, every payment is refused with 403, whatever the graph or a direct request does
- [x] A sign-off that arrives before the graph reaches its pause still ends in one payment
- [x] With the agent's service down, the sign-off returns 200, the claim shows as in progress, and the next run or the service's next start pays it
- [x] The service ignores a claim that isn't signed off, and calling it twice for one claim pays once
- [x] The end-to-end tests use a stand-in on port 8003, and check that a sign-off with the mouse and one with the keyboard each reach it
- [x] `npm run dev` starts all three on Windows, listening on localhost only, and stops them together
- [x] The claim page looks right in light and dark mode at each stage: held, signed off, and paid
- [x] Specification: `claims.md` (states and FR-PAY-05), `dashboard.md`, `api.md`, `agent.md`, `security.md`, `operations.md` (F-14, the agent's service is down), `architecture.md`, `REVIEW.md`, `TECH_STACK.md` and `PROCESS.md`

### Phase 6: live runs

Every run uses the default model and starts with a reseed of Supabase.

- [x] **A capped run.** `uv run -m agent --cap 5` works five claims and leaves 20 waiting. A claim over the limit waits for a sign-off. In the last trial that was CLM-1003, at $3,750
- [x] **A sign-off.** Signed off on the dashboard, it shows as paid within 5 seconds, with the handler and the time. (5.2 seconds at first. After a fix, 3.4 to 3.5 seconds, three times)
- [x] **A kill.** A run killed after a claim's first steps carries on the next time, with the same thread, the failures unchanged and one decision
- [x] **Connections.** Supabase shows at most 12 `postgres` connections during the run, read through its MCP server. (At most 8. Read with a query instead, as the MCP server wasn't signed in)
- [x] **Traces.** Langfuse's API shows the held claim's session with traces from before and after the sign-off
- [x] **A full, scored run** (D-03), with the score recorded whether or not it meets the targets. The instructions aren't changed to chase it
- [x] `npm run check` passes with `.env` moved out of the way, and `.env` is put back
- [x] `STATUS.md` has the results, the commands, the runbook and the new limits. `SPEC.md`, `quality.md`, `governance.md` and `docs/architecture/high-level-architecture.md` with its diagram match the product
- [x] The commit's evidence is gathered as section 6 of `REVIEW.md` asks

## 6. How the plan covers the intent

| Intent | Where |
| --- | --- |
| 1. The payout rules in our systems | Phase 1, D-15 |
| 2. Tracing in Langfuse | Phase 2, D-17 |
| 3. Our records on Supabase | Phase 3, D-04 to D-06 |
| 4. A sign-off picks the claim back up | Phase 5, D-09, D-10, D-12 |
| 5. Work survives a restart | Phase 4, D-02, D-07, D-08 |
| 6. Nothing happens twice | Phase 4, D-11 |
| At most 15 connections, 4 per process | D-13, checked in phase 6 |
| The checks need no Supabase, Langfuse or OpenRouter | D-04, phases 2 and 3, checked in phase 6 |

## 7. Not in this change

- Rejecting a held payout. The intent leaves it for later.
- Refusing a payout above the amount claimed (Q-07), and storing a handler's id with a sign-off (Q-15). Both stay open.
- Several runs at once. As today, start one run at a time (NFR-CONC-01): a second run would carry on with a claim the first is still working. The backend would still allow only one decision and one payment.
- Sign-in, and anything on AWS.
- A trace of the queue agent. The intent asks for the claims.

## 8. Risks

| Risk | What we do |
| --- | --- |
| 5 seconds from sign-off to paid is tight at 146 ms a round trip | Pay before recording the step or sending the trace, and measure it in phase 5 before the live run |
| A free Supabase project pauses after a week without use | A runbook entry: restore it from the Supabase dashboard |
| The tests never run on Postgres, by the intent's design | One set of queries, a compile test, and phase 3's checks on the real database |
| The agent now holds a password to the database that has our records | The graph uses it only for checkpoints, and a test checks that `agent/` has no SQL of its own. A separate database user would enforce it, and suits the move to the cloud |
| An old `undercover.db` lacks the new tables | `STATUS.md` says to reseed once after updating |

## 9. After the review

The review of commit a076f7b, on December 26, 2026, blocked the change with 11 findings. The engineer asked for all of them to be fixed. Each fix to the code has a test that fails without it.

| Finding | What was wrong | What changed |
| --- | --- | --- |
| F-1 | Two to-do lists written at once gave a 500 on Postgres | `write_todos` locks its run first, so the second list waits and then replaces the first |
| F-2 | Values such as infinity, a 400-digit quantity or a NUL character gave a 500 | Every value has limits (API-R5), and a 422 no longer repeats the value it refuses |
| F-3 | One claim that couldn't be settled stopped every run | Its line says so, and the run goes on (F-16 in the runbook). An approval is checked after rounding, so one of $0.00 can't be recorded |
| F-4 | The specification had old results, and said every requirement was met | Corrected. The shortfall in the length of the reasons is stated |
| F-5 | A payment didn't check again that the claim was approved | It's one conditional update, for an approval of that amount that isn't held |
| F-6 | The full run's output wasn't kept | It's in `live-run.md`, without the handlers' decisions |
| F-7 | Paying after a sign-off saves once at the end, and no decision said so | D-21, below |
| F-8 | An approval was missing from this plan | Section 4 |
| F-9 | On a new database, the agent's service connected before the schema existed | It connects once the backend is up, tries again when two processes set up at once, and closes its connections when it fails |
| F-10 | A second command could fail the claim that a run was working | D-20, below, approved with the rest of the fixes on December 26, 2026 |
| F-11 | A hotel with no nights paid $0, and a line of several items could hide one over the limit | The first is refused. The second is D-22, below |

| ID | Decision | Choice | Alternatives and trade-offs |
| --- | --- | --- | --- |
| D-20 | A second agent command while one runs | **Refuse it.** The command holds port 8004 on localhost while it runs, and nothing listens there. The system frees the port however the command ends, a kill included | A lock file would be left behind by a kill. Asking whether the claim's last step was recent would make people wait before they could carry on with a stopped claim |
| D-21 | Saving when only the payment is left | **Keep one save, at the end (`durability="exit"`).** Approved by the engineer on December 26, 2026. The intent asks for `"sync"`, which every other piece of work uses. Nothing can be lost: if the agent stops before the save, the next run pays again and the backend counts it as done. On a local Postgres with 146 ms added to each trip, a claim was paid 2.3 seconds after the agent picked it up, against 3.2 with `"sync"`. The page takes up to a second more. On Supabase the whole wait was 3.4 to 3.5 seconds, against the intent's 5 | Use `"sync"` here too, as the intent says. By that measurement the wait would be about 4.4 seconds, which leaves little to spare. It would need timing again on Supabase |
| D-22 | A line with several items at different prices | **Keep the rule, and write it down (FR-PAY-07).** Accepted for now by the engineer on December 26, 2026. The claims give one amount for lines such as "Four shirts", so the backend can't see each price. The limit counts each at the same price | Tell the agent in the tool's description to give items with prices of their own a line each. That changes what the model reads, so it needs a new scoring run |

The second review, of commit caede26 on the same day, found the code fixes sound, and blocked the change because D-21 is built and not approved. It also found:

| Finding | What was wrong | What changed |
| --- | --- | --- |
| F-12 | D-21 is built, and only proposed | The engineer approved D-21 on December 26, 2026 |
| F-13 | `governance.md` listed D-22 as approved, which it wasn't, and `STATUS.md` said every finding was fixed | Both corrected |
| F-14 | `STATUS.md` named the claims the agent got wrong and what the handler decided. With `live-run.md`, that gave away every handler's decision | `STATUS.md` gives the misses by difficulty only. The old text is still in the git history, on GitHub too. The engineer decided on December 26, 2026 to leave it there. Removing it would mean rewriting pushed history |
| F-15 | One slow reply from the backend as a claim was settled still stopped the run | It's reported in the claim's line, like a refusal |
| F-16 | The agent isn't told that a line's items are counted at one price | Part of D-22 |

The third review, of commit 9869d41 on the same day, found no blockers and asked for changes:

| Finding | What was wrong | What changed |
| --- | --- | --- |
| F-17 | `STATUS.md` left out that the git history question waits for the engineer | Both open decisions are named there and in this plan |
| F-18 | After a late reply, a claim's line promised that the next run would try again, even when the claim had been left for a handler | The line says the claim isn't confirmed, and that the next run tries again only if it isn't finished |
| F-19 | This plan didn't say that D-20 was approved | It does, in the first table |
| F-20 | Three small inconsistencies in the specification | Corrected |

It also asked for the evidence that was missing, an API diff and a table from requirements to tests. Both are in `evidence.md`.

The fourth review, of commit b71b882 on the same day, found no blockers and no fault in the code, and asked for changes:

| Finding | What was wrong | What changed |
| --- | --- | --- |
| F-21 | VC-50, the proof that no client can pay a held claim, named a test that phase 4 had replaced | It names the replacement, `test_an_approval_over_the_limit_waits_unpaid` |
| F-22 | "If it isn't finished" could be misread for a claim that a handler must deal with | The line points to the dashboard instead |
| F-23 | Three small gaps in `evidence.md` | Filled |

It also needs two things from the engineer:

- Approval of the changes to `docs/specs/` and `docs/SPEC.md` made after the first review, for F-12 to F-22. Approved on December 26, 2026.
- Confirmation of the live run's score, by running `uv run -m scoring` while Supabase still holds that run, or by accepting `live-run.md` as the record. The engineer accepted the record on December 26, 2026, and the score wasn't run again. A review agent can't do live runs.

The fifth review, of commit 0f738d2 on the same day, approved it, with two new findings that don't block:

| Finding | What was wrong | What changed |
| --- | --- | --- |
| F-24 | The runbook didn't say that the next run pays an approved claim whose payment wasn't confirmed | It says so. The engineer approved the change to the specification on December 26, 2026 |
| F-25 | The reviewer couldn't tell who pushed the branch to GitHub | The agent's session log has no push in it. The engineer can confirm it was them |

Following `docs/IMPROVE.md`, the engineer approved three improvements, for mistakes the checks didn't catch:

| Mistake | Improvement |
| --- | --- |
| The specification named a test that had been replaced, through three reviews (F-21) | `backend/tests/test_docs.py` fails when `docs/`, outside `docs/changes/`, names a test that doesn't exist |
| The documents recorded an approval that wasn't given, then left out an open decision (F-13, F-17) | A rule in `AGENTS.md`: record only what the student decided |
| The documents gave away handlers' decisions, on this change and an earlier one (F-14) | A rule in `AGENTS.md`: keep them out |

Two more edits were made while following `docs/IMPROVE.md`, and weren't part of that approval, although the message of commit 483f2e9 says so of the first: `docs/IMPROVE.md` now says to run it before the last review, and the list of changes in `AGENTS.md` has its two missing rows.

The sixth review, of commit 483f2e9 on the same day, found no blockers and asked for changes:

| Finding | What was wrong | What changed |
| --- | --- | --- |
| F-26 | `STATUS.md` said the reviews' problems were fixed, when the risk with a line of several items is accepted and still there | It names what the engineer decided to leave |
| F-27 | A commit message said the engineer had approved an edit that wasn't in the approval | Corrected above |
| F-28 | The check on test names missed some forms, and would fail on a quoted command or API path | It finds Python names in any form, searches subfolders, and skips commands and API requests |

The fixes to F-1, F-2, F-5 and F-9 were also checked on a local Postgres 17, which was deleted afterwards. The results are in `docs/STATUS.md`.
