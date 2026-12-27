# Status

The product is built as `docs/SPEC.md` describes it. **`manish-swarm` is being built** from `docs/changes/manish-swarm/plan.md`. Phase 1 is done: GPT-6 Luna is the default model, and the cost and time of the agent's work are recorded for every claim. So is phase 2: a dispatcher with no model works the queue with up to 25 claim agents at once, in place of the queue agent and its to-do list. And phase 3: a handler starts a dispatch on the queue page. And phase 4: evaluations on copies of our labelled claims, scored by the backend. And phase 5: a Scoreboard page that starts evaluations and compares them. Reseed once after updating, because the tables have changed. The last live run, below, was with the queue agent.

The change before it, `manish-durable`, is built from `docs/changes/manish-durable/plan.md`, all six phases. The reviews of December 26, 2026 found faults in the product and its documents. They're fixed, except for three things the engineer decided to leave: a line of several items can hide one over the limit, so a claim could be overpaid (D-22, accepted for now), paying a signed-off claim saves once and not after every step (D-21), and old commits still hold some of the handlers' decisions (F-14). Section 9 of the plan has the details, and the known limits are listed below. It added:

- the payout rules in the backend, with a tool that lets the claim agent use them
- traces of the agent's work on each claim in Langfuse, when its keys are in `.env`
- UnderCover's records on Supabase
- a claim agent that carries on from its last saved step after a stop
- a sign-off that the agent picks up by itself, to pay the claim

The held-out claims haven't been run yet. The engineer settled how on December 27, 2026 (Q-17): an evaluation works copies of them.

## Running it

- `npm run dev` starts the backend on port 8000, the agent's service on port 8002 and the dashboard on http://localhost:5173, and Ctrl+C stops all three. After updating to `manish-durable`, reseed once with `npm run seed`: the tables have changed. It needs `.env`, and uses the database in its `DATABASE_URL`, which is Supabase's session pooler, or SQLite when that's empty.
- `npm run seed` rebuilds that database from `data/`, putting every claim back in the queue. It works while the app runs. If an older `undercover.db` lacks a table, reseed once.
- `uv run -m backend.seed` does the same for the SQLite file, whatever `.env` says.
- A dispatch works the queue: every claim in progress, unpaid or waiting, oldest submitted first, with up to N claim agents at once, N being from 1 to 25. The agent's service runs it in the background and prints a line for each claim in `npm run dev`'s output. To start one, choose N on the queue page, 3 to start with, and press "Start a dispatch". The page then follows it. Ctrl+C on `npm run dev` stops it at once.

- `uv run -m agent CLM-1001` works one claim and prints its line, such as `CLM-1001  approve  $420.00  paid`. Ctrl+C stops it at once, and the same command, or the next dispatch, carries on. Only one of these runs at a time: the command says the agent is already running and exits with code 1 while a dispatch or another command runs, and the queue page says so when a start is refused.
- In both, a claim that fails goes back in the queue with its failure counted, or is left for a handler on its second failure. One that hits a rate limit or a timeout carries on as the same attempt. Both use the real model, `openai/gpt-6-luna` by default, through OpenRouter.
- `uv run -m scoring` scores the decisions in the running backend against the handlers' decisions in `data/evals/decisions.json`. It prints one line per claim, totals by difficulty, and the headline over every claim, manual ones included, against the targets in `docs/specs/quality.md` (NFR-QUAL-01). A claim left for a handler counts as undecided. It exits 1 when a target is missed.
- An evaluation works copies of our labelled claims with the real model and scores them, and leaves the queue alone. To start one, open Scoreboard, choose the evaluation set (the queue's 25 claims) or the held-out set (25 more), all of it or the tiny five, and N, and press "Start an evaluation". The page lists every evaluation with its scores until the next reseed, and each opens to its claims.

- `uv run -m scoring.latency` times 1,000 reads across the read operations against the running backend, and prints the p50 and p95.

## Runbook

What an operator sees when a run goes wrong, and what to do. A claim that fails is counted and goes back in the queue on its own, or is left for a handler on its second failure, so most failures need nothing. A claim whose dispatch was stopped is carried on by the next one, so it needs nothing either. To start such a claim afresh instead, this command, with the backend running, returns it to the queue without counting a failure. It keeps the claim's steps and refuses with 409 a claim that isn't in progress or has a decision:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/claims/CLM-1001/return
```

| Failure | What you see | What to do |
|---|---|---|
| F-01: the backend is down when the agent starts | The command stops with a connection error before it works the claim, and nothing changes. The service logs "dispatch failed" | Start the backend with `npm run dev` and start again |
| F-02: the model provider refuses a call or runs out of credit | After two retries, the line says the claim "failed once, back in the queue" with the reason, and the dispatch moves on | The same dispatch tries it once more. If many claims fail, stop with Ctrl+C and check the OpenRouter key and credit |
| F-17: the model provider limits the rate of calls, or times out | The claim is slow, then its line says "left in progress: ModelRateLimitError" or "ModelTimeoutError". No failure is counted | Start another dispatch, which finishes it. If it keeps happening, use fewer claim agents |
| F-03: a claim is stuck in progress, or approved and unpaid, because a dispatch stopped partway | "In progress" on the queue, or an approval with no payment, and no new steps on the claim page | The next dispatch carries on with it from its last saved step. To do it now, run `uv run -m agent <claim id>`, which is refused while a dispatch or another command runs. If the service restarted because a file in `agent/` changed, this is what you see |
| F-04: the claim agent ends without a decision | The line says "failed once, back in the queue: The agent ended without a decision" | Read its steps on the claim page to see why. The dispatch tries it once more |
| F-05: a claim agent loops on tool calls | It stops after 30 model calls, and the line says "TooManyModelCalls" | As F-04 |
| F-15: Supabase can't be reached | The dashboard shows an error, and requests take up to 10 seconds and fail with 500 | A free project pauses after a week without use. Restore it from Supabase's dashboard, then refresh |
| F-16: the backend refuses to fail or pay a claim, or is too slow | Its line says "not confirmed", with the reason, and the dispatch goes on | Look at the claim on the dashboard, which shows what was recorded. If it's still waiting or in progress, the next dispatch works it again. If it's decided and shows "Not paid yet", the next dispatch pays it. If the line repeats in each dispatch, return the claim to the queue with the command above, or reseed if it has a decision |
| F-18: a start on the dashboard is refused | The form says "The agent is already running", or "The agent's service isn't running" | Wait for the run or the command to end, or start the service with `npm run dev` |
| F-19: an evaluation stops partway | It's shown as stopped, with its claims and no scores | Start another one. Nothing carries on with it |
| F-13: a claim fails twice | Its line says "failed twice, left for a handler", and the queue shows "Left for a handler" | A handler decides it outside the product. The agent won't work it again |
| F-14: the agent's service is down when a handler signs off | The claim page keeps saying "The agent is paying the claim.", and the backend's log has "The agent wasn't told" | The sign-off is saved. Start the service with `npm run dev`, which pays the claim when it starts. The next dispatch pays it too |

`npm run seed` also clears a stuck claim, but it puts every claim back in the queue and clears every decision.

## Review

Every change is reviewed against `docs/REVIEW.md`, the quality and governance contract. It covers what to inspect, how severe a finding is, the release blockers, and the evidence a change needs. There's no CI.

- **The review agent:** `.claude/agents/pr-reviewer.md`, a read-only Claude Code subagent. Ask for "a review of this branch" or "a review of pull request 12", and it returns a report with a verdict: approve, changes requested or blocked. It reruns the checks in section 9 of `docs/REVIEW.md` itself.
- **Protected paths:** a change to the spec, the brief, the data, the instructions, the build configuration or the course's folders needs its owner's recorded approval (R-PROC-03).

On December 25, 2026, the section 9 checks passed on this branch, with `.env` moved away: `npm run check`, the answer-key, secrets and threshold checks, `uv lock --check`, `npm ls --all` and `npm audit --audit-level=high`. The audit first failed on a new high-severity advisory for `parse5` (GHSA-wp8c-jm64-5g84), which only the dashboard's tests use. The engineer approved `npm audit fix` that day, which changed `package-lock.json` only: `parse5` to 8.1.1, `entities` to 9.0.0 and `semver` to 6.3.2. All the checks then passed again. The audit still reports 3 moderate advisories in `vitest` 5.0.2 and its packages, which `npm audit fix` leaves. `vitest` 5.1.2 is out, and is outside the affected versions.

On December 26, 2026, after the review's fixes, `npm run check` passed again: 302 Python tests with 98.80% coverage, 36 dashboard tests with every statement covered, and 9 end-to-end tests.

The tests run on SQLite, so the fixes that depend on Postgres were also checked by hand that day, on a local Postgres 17 without TLS:

- Two to-do lists written at once: both accepted, 30 times out of 30, with one whole list kept each time. Before the fix, the reviewer got a 500 every time.
- Three payments of one claim at once: all answered 200 with one payment, 6 times out of 6. A payment at the same moment as a reseed left the claim waiting and unpaid, 6 times out of 6.
- Two processes setting up the agent's tables at once: both succeeded, 25 times out of 25.
- The tests of values, the workflow, runs and races: 131 passed. One can't run there because it writes to the SQLite file, and the reseed race was left out because Postgres makes the reseed wait.

## Non-functional checks

- **Latency (NFR-PERF-02):** on December 8, 2026, against a freshly seeded backend on this Windows machine, two runs of 1,000 reads each gave a p50 of 1.3 to 1.4 ms and a p95 of 1.7 ms. The target is a p95 under 200 ms. On December 25, 2026, after the move to SQLAlchemy, SQLite gave 1.7 ms and 2.2 ms, and Supabase 146 ms and 438 ms over 240 reads: each query is a trip over the internet, and some reads need two or three.
- **Listening addresses (SEC-11):** the backend listens on `127.0.0.1:8000`, the agent's service on `127.0.0.1:8002` and the dashboard on `::1:5173` (localhost), checked with `netstat` on December 25, 2026. Vite reports that it isn't exposed to the network.

## Built

- `backend/`: a database seeded from `data/` (from `data/evals/` only in `evaluations.py`), created on startup when missing: the `undercover` schema on Supabase when `DATABASE_URL` is set, or SQLite at `undercover.db` or the path in `UNDERCOVER_DB`. `database.py` has one set of SQLAlchemy Core tables and queries for both. A seed (`seed.py`) is all or nothing. Read operations: `health`, `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `list_handlers`, `list_steps`, `get_instructions`. Workflow operations: `start_claim`, `record_step`, `calculate_payout`, which applies the payout rules in `payout.py` and changes nothing, `record_decision`, `pay_claim`, `sign_off_claim`, `fail_claim`, and `return_claim` for an operator. Cost and time operations (`work.py`): `start_work`, `record_model_call` and `finish_work`. Run operations (`runs.py`): `start_dispatch`, which asks the agent's service (`agent_service.py`) and writes nothing, `create_dispatch`, `record_run_claims`, `finish_run`, `stop_runs` and `get_latest_dispatch`, which gives each claim with its cost and time, and the summary from the records. Evaluation operations (`evaluations.py`): `start_evaluation`, which asks the agent's service, `create_evaluation`, which copies the claims of a labelled set, and `list_evaluations` and `get_evaluation`, which score them. That file is the only one that reads `data/evals/` or queries the labels. Lookup operations: `list_sections` and `read_section`, a section at a time of the policy wording and the claims manual, which the seed stores. `fail_claim` sends a claim in progress back to the queue with its failure counted, or leaves it for a handler on its second failure. `list_unfinished_claims` lists the claims a stopped run left. Each state change is one conditional update, so two requests at once make one change. The same decision or payment again returns the claim and changes nothing. A claim moves from waiting to in progress to decided, or to waiting for sign-off when an approval pays over the limit in `company.json`. `pay_claim` refuses such a payout with a 403 until a handler signs off. `sign_off_claim` records who and when, and tells the agent's service, which pays. The agent's instructions are in `backend/instructions/claim.md`. `get_instructions` serves them, and they don't hold the wording or the manual. A test checks that every operation follows the API rules.
- `agent/`: the claim agent is a LangGraph graph (`graph.py`) with four nodes: `agent`, `tools`, `sign_off` and `pay`. It saves its progress after every step (`checkpoints.py`), in our schema on Supabase, or in memory when `DATABASE_URL` is empty. `start(claim_id, thread_id)` starts the claim, fetches its instructions from the backend and works the claim with seven tools named after backend operations: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `calculate_payout` and `record_decision`. The claim's own tools are bound to its id, so the model can't read or decide another claim, and the graph pays, not the model. A claim agent stops after 30 model calls, and `carry_on` picks up a claim that was stopped. The agent's service (`service.py`) does the same for a claim a handler has signed off, when the backend tells it to and when it starts. Each model call times out after 120 seconds and is tried again twice. It records every tool call, tool result and message as a step, and each section it reads as a `read` step. `tracing.py` puts all the work on a claim's thread in one Langfuse session, named after both. `main.py` starts a claim or carries on with it, fails one left undecided at the end, pays an approval that's due and unpaid, and reports the claim in one line from the backend's record: `work(claim_id, run)` for the dispatcher, which also tries a failed claim once more, and `work_claim(claim_id)` for the command. `dispatcher.py` is a second LangGraph graph, with no model: it lists the claims, sends each to a worker with at most N at once, retries a claim that hits a rate limit or a timeout after about 10, 20 and 40 seconds, and leaves one that still can't be finished for the next dispatch. Each claim has a saver of its own on a shared pool of 4 connections. The service runs one dispatch or evaluation at a time in the background (`POST /dispatches`, `POST /evaluations`). An evaluation uses the same dispatcher and claim agent on the backend's copies, and clears each copy's saved progress when it ends, and `lock.py` holds port 8004 so the command and a dispatch can't run at once.
- `dashboard/`: the queue (`/`), with counts by state, a form that starts a dispatch, the latest one with its claims, cost, time and summary, and a line per claim. A claim in full (`/claims/:claimId`), with its policy, earlier claims, any failures, the decision and payment, the agent's steps as it works, what the agent read, and a sign-off form for a held payout. The scoreboard (`/scoreboard`), with a form that starts an evaluation and every evaluation's scores, and one evaluation's claims beside the handlers' decisions (`/scoreboard/:runId`). A copy's claim page has no sign-off form. The agent's instructions (`/instructions`), read only. The queue, the run, the scoreboard and a claim page refresh every two seconds, and a claim being paid after a sign-off every second. Styled to `BRAND.md` in light and dark mode.
- `e2e/`: tests of the pages, the agent's steps and the sections it read appearing on a claim page, a dispatch's claims, cost and summary updating on the queue page, a dispatch and an evaluation started on the dashboard reaching the stand-in, the scoreboard following an evaluation to its scores, and a handler signing off a held payout, which a stand-in for the agent's service on port 8003 then pays. Playwright runs its own backend on port 8001 with `e2e/undercover.db`, and its own dashboard on port 5174, so it never touches `npm run dev`'s. Stop `npm run dev` before `npm run check` or `npm run e2e`, though: Vite 8.4 refuses to start a second dev server for the same project.

## Last live run

On December 25, 2026, on Supabase after a reseed, `uv run -m agent` with `deepseek/deepseek-v4.1-flash` (the default, at low reasoning effort) worked all 25 claims in 21 minutes: 16 approve, 5 decline and 4 refer, with no failures and none undecided. Three approvals were over $1,000 and waited for sign-off (CLM-1003 at $3,750, CLM-1008 at $2,240 and CLM-1011 at $1,150). The other 13 were each paid their payout, and no decline or referral was paid. No claim was left in progress.

`uv run -m scoring` on that run met every target and exited 0:

| Measure | Result | Target (NFR-QUAL-01) |
|---|---|---|
| Decision matches the handler | 92% (23 of 25) | At least 90% |
| Payout matches the handler | 92% (23 of 25) | At least 85% |
| Handler-declined claims approved | 0 | 0 |
| Routine claims (15) | Decision 100%, payout 100% | |
| Hard claims (5) | Decision 80%, payout 80% | |
| Manual claims (5) | Decision 80%, payout 80% | |
| Reasons of two or three sentences | 10 of 25 | None. In the pilot's run it was 25 of 25 |
| Sections that name the wording | 25 of 25 | |

The agent missed one hard claim and one manual one. Which claims they were, and what the handlers decided, stays out of the documents, because agents that work on the product read them (SEC-03). `uv run -m scoring` shows them. The instructions weren't changed to chase the scores (D-03). This was one run, and the model's answers vary from run to run. Whether they're good enough is for the head of claims operations, who hasn't yet confirmed the targets.

- **Time per claim (NFR-PERF-01):** from the traces, half the claims took 46 seconds or less, 95% took 53 seconds or less, and the longest took 61 seconds.
- **Tokens (NFR-COST-01):** 734,378 in 148 model calls, about 29,400 a claim, from the traces. Langfuse has no price for this model, so it shows no cost in dollars.
- **Connections:** at most 8 of Supabase's 15 during these runs, against our limit of 12. They were counted with a query every 5 seconds, because the Supabase MCP server wasn't signed in.
- **Traces:** each of the 25 claims has its own session. A held claim's session has a trace from before the sign-off and one from after it.

The other live checks that day, each on Supabase after a reseed:

- **A capped run:** `uv run -m agent --cap 5` worked CLM-1001 to CLM-1005 in 4 minutes 32 seconds and left 20 waiting. All 5 were approved, 4 were paid, and CLM-1003 waited for sign-off.
- **A sign-off:** on the dashboard, CLM-1003 first showed as paid after 5.2 seconds, over the 5-second target. After a fix, three sign-offs in a row, on claims held with a stub model, took 3.4 to 3.5 seconds.
- **A kill:** `uv run -m agent CLM-1003` was killed after its first 4 steps. The next command carried on with the same thread and no failure counted, and decided once.
- **Browser checks** used the browser in the coding agent's app, since the Playwright MCP server didn't start.

The full run's console output and its score are in `docs/changes/manish-durable/live-run.md`.

The live run also found that claims worked from the queue lost their session in Langfuse, because the claim's graph ran as part of the queue agent's. That's fixed, with a test that failed before.

The pilot's live run, on December 8, 2026, scored 95% on decisions and 85% on payouts over the 20 claims that don't need the manual.

- **Held-out run:** not run.

## Known limits

The gaps the specification marks, and what became of each:

| Gap | Disposition |
|---|---|
| FR-EVAL, INTG-05 and the scoring run (`docs/specs/scoring.md` and `docs/specs/quality.md`) | Closed: `scoring/` scores a run against `data/evals/`, run by hand after a live run |
| EC-09, F-07: two requests at once | Closed: each state change is one conditional update, and the loser gets a 409 |
| FR-LC-08, F-03: a claim stuck in progress | Closed: `return_claim` (G-03), see the runbook |
| FR-AGT-12, F-05: no turn limit | Closed: 25 model turns per run (G-01), and 30 model calls since `manish-durable` |
| FR-AGT-13, SEC-05: the tools took any claim id | Closed: the tools are bound to the run's claim (G-02) |
| EC-07: a payout above the amount claimed or the plan's maximum isn't refused | Open: Q-07, not in this plan. The $1,000 hold and scoring are the only checks. `calculate_payout` applies every limit, but a decision isn't held to it |
| EC-08: a section that isn't in the wording isn't refused | Reported in scoring, as Q-08 (b) proposes: 25 of 25 named the wording in the last run |
| OBS-04: no run record of model, time and tokens per claim | Closed: each piece of work on a claim records its time, and each model call its tokens and cost |
| NFR-CONC-01: one run at a time | Closed for one machine: a second run is refused (FR-AGT-29). One run works up to 25 claims at once |
| FR-AGT-06: reasons of two or three sentences | Open: 10 of 25 in the last run. It's measured, not enforced (Q-09), and the head of claims operations hasn't accepted the shortfall |
| FR-PAY-07: several items on one line | Accepted for now (D-22), and open: the limit counts them at the same price each, so a line can hide an item over the limit, and the claim could be overpaid. Telling the agent to split them changes what the model reads, so it needs a scoring run |
| SEC-13: the agent and the backend share one database user | Open: a user of its own is proposed for the move to the cloud |
| OBS-06: the scoring report isn't saved | Open: G-06 not approved. Rerun `uv run -m scoring` against the backend to see it again |
