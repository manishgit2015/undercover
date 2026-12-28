# Status

**`manish-improve` is built** from `docs/changes/manish-improve/plan.md`, on top of `manish-swarm`, which must be merged first. It hasn't been reviewed. Handlers sign in to the dashboard, and only Dana Whitfield can sign off payouts over the limit. The claim agent's instructions, model and reasoning effort are kept in versions, shown on a Configuration page, and the platform's settings on a Settings page, which also sets the appearance. A judge grades how well the agent explained each decision in an evaluation. The improver proposes changes in rounds, which are started, followed, decided and stopped on an Improvement page. Reseed once after updating, because the tables have changed.

The product is built as `docs/SPEC.md` describes it. **`manish-swarm` is built** from `docs/changes/manish-swarm/plan.md`, all six phases. Its first review, on December 27, 2026, found it blocked. The faults it found in the code are fixed, the most serious a way for the agent to read the handlers' decisions, which the live runs never used (`live-run.md`). Its later reviews found a race in recording a run's claims, which is fixed, and a possible one in creating runs, which the product's limit of one run at a time prevents (EC-35). It added:

- GPT-6 Luna as the default model, and the cost and time of the agent's work recorded for every claim
- a dispatcher with no model, which works the queue with up to 25 claim agents at once, in place of the queue agent and its to-do list
- a form on the queue page that starts a dispatch
- evaluations on copies of our labelled claims, scored by the backend and compared on a Scoreboard page

**One thing stands between it and a release.** The live runs of December 27, 2026 are below:

- **It misses its quality targets:** every one on the queue, and one of three on the held-out claims. The engineer reported that the head of claims operations accepted the shortfall. `docs/REVIEW.md` blocks a release until that's recorded in their own words, or the scores meet the targets (RB-14).

Reseed once after updating, because the tables have changed.

The change before it, `manish-durable`, is built from `docs/changes/manish-durable/plan.md`, all six phases. The reviews of December 26, 2026 found faults in the product and its documents. They're fixed, except for three things the engineer decided to leave: a line of several items can hide one over the limit, so a claim could be overpaid (D-22, accepted for now), paying a signed-off claim saves once and not after every step (D-21), and old commits still hold some of the handlers' decisions (F-14). Section 9 of the plan has the details, and the known limits are listed below. It added:

- the payout rules in the backend, with a tool that lets the claim agent use them
- traces of the agent's work on each claim in Langfuse, when its keys are in `.env`
- UnderCover's records on Supabase
- a claim agent that carries on from its last saved step after a stop
- a sign-off that the agent picks up by itself, to pay the claim

## Running it

- **Signing in:** the dashboard needs a handler's email address, from `data/handlers.json`, and their password. The handlers were added to the Supabase project at the end of `labs/week2day5.ipynb`. `.env` needs `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`, both from Supabase's dashboard and both public.
- `npm run dev` starts the backend on port 8000, the agent's service on port 8002 and the dashboard on http://localhost:5173, and Ctrl+C stops all three. After updating to `manish-durable`, reseed once with `npm run seed`: the tables have changed. It needs `.env`, and uses the database in its `DATABASE_URL`, which is Supabase's session pooler, or SQLite when that's empty.
- `npm run seed` rebuilds that database from `data/`, putting every claim back in the queue. It works while the app runs. If an older `undercover.db` lacks a table, reseed once.
- `uv run -m backend.seed` does the same for the SQLite file, whatever `.env` says.
- A dispatch works the queue: every claim in progress, unpaid or waiting, oldest submitted first, with up to N claim agents at once, N being from 1 to 25. The agent's service runs it in the background and prints a line for each claim in `npm run dev`'s output. To start one, choose N on the queue page, 3 to start with, and press "Start a dispatch". The page then follows it. Ctrl+C on `npm run dev` stops it at once.

- `uv run -m agent CLM-1001` works one claim and prints its line, such as `CLM-1001  approve  $420.00  paid`. Ctrl+C stops it at once, and the same command, or the next dispatch, carries on. Only one of these runs at a time: the command says the agent is already running and exits with code 1 while a dispatch or another command runs, and the queue page says so when a start is refused.
- In both, a claim that fails goes back in the queue with its failure counted, or is left for a handler on its second failure. One that hits a rate limit or a timeout carries on as the same attempt. Both use the real model, `openai/gpt-6-luna` by default, through OpenRouter.
- `uv run -m scoring` scores the decisions in the running backend against the handlers' decisions in `data/evals/decisions.json`. It prints one line per claim, totals by difficulty, and the headline over every claim, manual ones included, against the targets in `docs/specs/quality.md` (NFR-QUAL-01). A claim left for a handler counts as undecided. It exits 1 when a target is missed, and takes no arguments.
- An evaluation works copies of our labelled claims with the real model and scores them, and leaves the queue alone. To start one, open Scoreboard, choose the evaluation set (the queue's 25 claims) or the held-out set (25 more), all of it or the tiny five, and N, and press "Start an evaluation". As it finishes, the judge grades the agent's explanations, which takes up to 15 seconds. It isn't called when `MODEL_NAME` is set. The page lists every evaluation with its scores until the next reseed, and each opens to its claims.

- An improvement round has the improver, a second agent, propose one change to the claim agent. To start one, sign in as Dana Whitfield, open Improvement and press "Start a round". It first runs what the current version lacks of three evaluations, then waits for you to approve or reject the change on the same page. An approved change is evaluated three times and kept only if our rule says so. The round may then propose a new recipe for itself, and waits again. It uses the real models, and stops spending at the limit on the Settings page, $0.50 to start with. A round that waits survives a restart, and one at work doesn't.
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
| F-18: a start on the dashboard is refused | The page says what's running, such as "A dispatch is running" or "The improver is working on round 3", or "The agent's service isn't running" | Wait for the run or the command to end, or start the service with `npm run dev` |
| F-19: an evaluation stops partway | It's shown as stopped, with its claims and no scores | Start another one. Nothing carries on with it |
| F-20: Supabase Auth can't be reached | The sign-in page says "The sign-in service can't be reached", or an action says "Your sign-in can't be checked just now" | Check Supabase's status, or restore a paused project from its dashboard, then try again. The agent carries on meanwhile |
| F-21: the judge fails or is slow | An evaluation shows claims as "Not graded", and the backend's log says which, with the kind of error | Its other scores stand. Check OpenRouter's status, the key and its credit, then start another evaluation for the grade |
| F-22: a round stops by itself | It shows as stopped, and says why | The version in use stays as it was. Put right what it names, such as the spending limit in the settings, then start another round |
| F-23: a round waits and nobody decides | It says what it's waiting for | Approve or reject the proposal, or stop the round. Everything else runs meanwhile |
| F-13: a claim fails twice | Its line says "failed twice, left for a handler", and the queue shows "Left for a handler" | A handler decides it outside the product. The agent won't work it again |
| F-14: the agent's service is down when a handler signs off | The claim page keeps saying "The agent is paying the claim.", and the backend's log has "The agent wasn't told" | The sign-off is saved. Start the service with `npm run dev`, which pays the claim when it starts. The next dispatch pays it too |

`npm run seed` also clears a stuck claim, but it puts every claim back in the queue and clears every decision.

## Review

Every change is reviewed against `docs/REVIEW.md`, the quality and governance contract. It covers what to inspect, how severe a finding is, the release blockers, and the evidence a change needs. There's no CI.

- **The review agent:** `.claude/agents/pr-reviewer.md`, a read-only Claude Code subagent. Ask for "a review of this branch" or "a review of pull request 12", and it returns a report with a verdict: approve, changes requested or blocked. It reruns the checks in section 9 of `docs/REVIEW.md` itself.
- **Protected paths:** a change to the spec, the brief, the data, the instructions, the build configuration or the course's folders needs its owner's recorded approval (R-PROC-03).

On December 28, 2026, every part of `npm run check` passed with `.env` moved away, on change `manish-improve`: 646 Python tests with 99% coverage, 85 dashboard tests with every line covered, and 17 end-to-end tests.

On December 25, 2026, the section 9 checks passed on this branch, with `.env` moved away: `npm run check`, the answer-key, secrets and threshold checks, `uv lock --check`, `npm ls --all` and `npm audit --audit-level=high`. The audit first failed on a new high-severity advisory for `parse5` (GHSA-wp8c-jm64-5g84), which only the dashboard's tests use. The engineer approved `npm audit fix` that day, which changed `package-lock.json` only: `parse5` to 8.1.1, `entities` to 9.0.0 and `semver` to 6.3.2. All the checks then passed again. The audit still reports 3 moderate advisories in `vitest` 5.0.2 and its packages, which `npm audit fix` leaves. `vitest` 5.1.2 is out, and is outside the affected versions.

On December 27, 2026, `npm run check` passed with `.env` moved away before the live runs, and its checks passed again after the fixes they led to, on change `manish-swarm`: 428 Python tests with 99.20% coverage, 50 dashboard tests with every statement covered, and 12 end-to-end tests.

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

- `backend/`: a database seeded from `data/` (from `data/evals/` only in `evaluations.py`), created on startup when missing: the `undercover` schema on Supabase when `DATABASE_URL` is set, or SQLite at `undercover.db` or the path in `UNDERCOVER_DB`. `database.py` has one set of SQLAlchemy Core tables and queries for both. A seed (`seed.py`) is all or nothing. Read operations: `health`, `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `list_steps`. Workflow operations: `start_claim`, `record_step`, `calculate_payout`, which applies the payout rules in `payout.py` and changes nothing, `record_decision`, `pay_claim`, `sign_off_claim`, `fail_claim`, and `return_claim` for an operator. Cost and time operations (`work.py`): `start_work`, `record_model_call` and `finish_work`. Run operations (`runs.py`): `start_dispatch`, which asks the agent's service (`agent_service.py`) and writes nothing, `create_dispatch`, `record_run_claims`, `stop_runs` and `get_latest_dispatch`, which gives each claim with its cost and time, and the summary from the records. Evaluation operations (`evaluations.py`): `start_evaluation`, which asks the agent's service, `create_evaluation`, which copies the claims of a labelled set, and `list_evaluations` and `get_evaluation`, which score them. `finish_run` is there too, because finishing an evaluation has the judge (`judge.py`) grade its explanations. That file is the only one that reads `data/evals/` or queries the labels. Lookup operations: `list_sections` and `read_section`, a section at a time of the policy wording and the claims manual, which the seed stores. `fail_claim` sends a claim in progress back to the queue with its failure counted, or leaves it for a handler on its second failure. `list_unfinished_claims` lists the claims a stopped run left. Each state change is one conditional update, so two requests at once make one change. The same decision or payment again returns the claim and changes nothing. A claim moves from waiting to in progress to decided, or to waiting for sign-off when an approval pays over the limit in the settings. `pay_claim` refuses such a payout with a 403 until a handler signs off. `auth.py` checks the token of the signed-in handler on every action a handler takes, against Supabase Auth's public keys, and `get_signed_in_handler` says who it is. `sign_off_claim` records who and when, and tells the agent's service, which pays. `configurations.py` keeps the versions of the claim agent's configuration and of the improver's recipe, works out what each changed, and serves the version a run uses, with no score. The seed makes version 1 of each from `claim.md` and `recipe.md` in `backend/instructions/`. `platform_settings.py` serves the settings and records each change. A test checks that every operation follows the API rules.
- `agent/`: the claim agent is a LangGraph graph (`graph.py`) with four nodes: `agent`, `tools`, `sign_off` and `pay`. It saves its progress after every step (`checkpoints.py`), in our schema on Supabase, or in memory when `DATABASE_URL` is empty. `start(claim_id, thread_id)` starts the claim, fetches its run's version of the configuration from the backend and works the claim with seven tools named after backend operations: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `calculate_payout` and `record_decision`. The claim's own tools are bound to its id, so the model can't read or decide another claim, and the graph pays, not the model. A claim agent stops after 30 model calls, and `carry_on` picks up a claim that was stopped. The agent's service (`service.py`) does the same for a claim a handler has signed off, when the backend tells it to and when it starts. Each model call times out after 120 seconds and is tried again twice. It records every tool call, tool result and message as a step, and each section it reads as a `read` step. `tracing.py` puts all the work on a claim's thread in one Langfuse session, named after both. `main.py` starts a claim or carries on with it, fails one left undecided at the end, pays an approval that's due and unpaid, and reports the claim in one line from the backend's record: `work(claim_id, run)` for the dispatcher, which also tries a failed claim once more, and `work_claim(claim_id)` for the command. `dispatcher.py` is a second LangGraph graph, with no model: it lists the claims, sends each to a worker with at most N at once, retries a claim that hits a rate limit or a timeout after about 10, 20 and 40 seconds, and leaves one that still can't be finished for the next dispatch. Each claim has a saver of its own on a shared pool of 4 connections. The service runs one dispatch or evaluation at a time in the background (`POST /dispatches`, `POST /evaluations`). An evaluation uses the same dispatcher and claim agent on the backend's copies, and clears each copy's saved progress when it ends, and `lock.py` holds port 8004 so the command and a dispatch can't run at once.
- `dashboard/`: a sign-in page before any other, and the signed-in handler in the header (`auth.ts` makes every call to Supabase Auth). The queue (`/`), with counts by state, a form that starts a dispatch, the latest one with its claims, cost, time and summary, and a line per claim. A claim in full (`/claims/:claimId`), with its policy, earlier claims, any failures, the decision and payment, the agent's steps as it works, what the agent read, and a sign-off button for a held payout, or why the handler can't sign it off. The scoreboard (`/scoreboard`), with a form that starts an evaluation and every evaluation's scores, and one evaluation's claims beside the handlers' decisions (`/scoreboard/:runId`). A copy's claim page has no sign-off form. The versions of the claim agent's configuration (`/configuration`), and what one changed (`/configuration/:version`). The platform's settings, with a question before a change, and the appearance (`/settings`). The queue, the run, the scoreboard and a claim page refresh every two seconds, and a claim being paid after a sign-off every second. Styled to `BRAND.md` in light and dark mode.
- `e2e/`: tests of signing in, against a stand-in for Supabase Auth on port 8005, the pages, an evaluation graded by a stand-in for the judge on port 8006, the agent's steps and the sections it read appearing on a claim page, a dispatch's claims, cost and summary updating on the queue page, a dispatch and an evaluation started on the dashboard reaching the stand-in, the scoreboard following an evaluation to its scores, a setting changed, the theme switched, and a handler signing off a held payout, which a stand-in for the agent's service on port 8003 then pays. Playwright runs its own backend on port 8001 with `e2e/undercover.db`, and its own dashboard on port 5174, so it never touches `npm run dev`'s. Stop `npm run dev` before `npm run check` or `npm run e2e`, though: Vite 8.4 refuses to start a second dev server for the same project.

## Last live run

On December 27, 2026, on Supabase after a reseed, with `openai/gpt-6-luna` at low reasoning effort. The runs' figures are in `docs/changes/manish-swarm/live-run.md`. They cost $0.106 in all.

**The queue.** A dispatch with 3 claim agents was killed after 13 claims, with 3 in progress. One with 25 then finished those and worked the other 9, in 46 seconds. All 25 claims were decided: 17 approve, 4 decline and 4 refer. The 3 approvals over $1,000 waited for sign-off, the other 14 were paid, and none was left in progress.

`uv run -m scoring` on it **missed every target** and exited 1:

| Measure | Result | Target (NFR-QUAL-01) | December 25, 2026, with DeepSeek V4.1 Flash |
|---|---|---|---|
| Decision matches the handler | 88% (22 of 25) | At least 90% | 92% |
| Payout matches the handler | 84% (21 of 25) | At least 85% | 92% |
| Handler-declined claims approved | 1 | 0 | 0 |
| Routine claims (15) | Decision 93%, payout 93% | | 100%, 100% |
| Hard claims (5) | Decision 80%, payout 80% | | 80%, 80% |
| Manual claims (5) | Decision 80%, payout 60% | | 80%, 80% |
| Reasons of two or three sentences | 25 of 25 | None | 10 of 25 |
| Sections that name the wording | 25 of 25 | | 25 of 25 |

Which claims it missed stays out of the documents (SEC-03). The instructions weren't changed to chase the scores. This was one run, and the model's answers vary from run to run. The engineer reported that the head of claims operations accepted them for this change. That isn't recorded in their own words, and they haven't yet confirmed the targets.

**The evaluations.** The queue was the same before and after each.

| Evaluation | Decision accuracy | Accuracy | Cost of mistakes | Straight through | Cost per claim | Time per claim |
|---|---|---|---|---|---|---|
| Held-out set, tiny five, 5 at once | 100% | 100% | $0 | 80% | $0.0011 | 25 s |
| Evaluation set, 25 at once. **Spoiled, don't use** | 40% | 40% | $750 | 16% | $0.0008 | 119 s |
| Evaluation set again, 25 at once, on the fixed backend | 88% | 80% | $522 | 88% | $0.0011 | 74 s |
| Held-out set, all 25, 25 at once | 88% | 88% | $1,666 | 88% | $0.0011 | 70 s |

Neither of the last two approved a claim that the handlers declined. On the held-out claims only the decision misses its target, by one claim. The queue's 25 claims scored 84% on payouts as a dispatch and 80% as an evaluation, so one run's score can move by a claim or two.

**What the runs found,** each fixed with a test that failed before:

- **The backend stalled with 25 claims at once.** More than 40 requests at once filled every thread of the server, so the ones holding a connection couldn't finish. Most of that evaluation's claims failed twice for want of an answer, so its scores say nothing about the agent. Requests now wait without holding a thread (EC-34). A rehearsal of the same evaluation, with a stub model and Supabase's delay, then finished with no failure, and no answer took over 3.6 seconds. The two evaluations of 25 since then had no failure and no timeout.
- **A claim killed at an unlucky moment was failed by mistake.** Of the 3 claims in progress at the kill, 2 carried on as the same attempt. The third had saved a step's result but not yet moved on, and was failed once, then worked afresh and decided. Such a claim now carries on too (EC-33).

**Speed (NFR-PERF-01).** A claim took 23 seconds on average with 3 at once, and 36 with 12 at once. Where the time went, from the traces:

| Average for a claim | 3 at once | 12 at once |
|---|---|---|
| The model | 7.6 s | 7.1 s |
| Tools, which call the backend | 6.1 s | 12.7 s |
| Recording steps, cost and time after each model call | 4.4 s | 9.4 s |
| Saving progress, and the rest | 3.9 s | 4.8 s |
| Paying | 0.5 s | 1.1 s |

So the extra time is spent waiting for the backend, which has 4 connections, and each statement is a trip to Supabase. **With 25 at once, a claim took 72 seconds on average, and none of the 50 finished within the proposed 60.** The whole evaluation is still quicker: 25 claims in under 90 seconds. For a quick answer on each claim, choose a smaller N.

- **Tokens and cost (NFR-COST-01):** 488,144 tokens and $0.027 for the queue's 25 claims.
- **A sign-off** was paid after 3.8 seconds.
- **Connections:** at most 9 of Supabase's 15 during the dispatch with 25, and 11 just after it with the checks connected, against our limit of 12. No claim in it failed for want of one. They were counted with a query every 5 seconds, because the Supabase MCP server wasn't signed in. During the two clean evaluations of 25 there were at most 8. The spoiled one was counted for its first 46 seconds only: 11, with the checks connected too.
- **Langfuse:** its API finds the dispatch's 12 claims by the tag `dispatch-2`. Run numbers start again after a reseed, so look at the time as well.
- **Browser checks** used the browser in the coding agent's app, since the Playwright MCP server didn't start.

Earlier runs are in their changes' folders: `docs/changes/manish-durable/live-run.md` for December 25, 2026.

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
| FR-AGT-06: reasons of two or three sentences | Met in the last run, 25 of 25, against 10 of 25 on December 25, 2026. It's measured, not enforced (Q-09) |
| NFR-QUAL-01: the quality targets | Open: missed by the queue on every measure, and by the held-out claims on the decision. The head of claims operations is reported to have accepted that for change `manish-swarm`, not yet in their own words |
| NFR-PERF-01: 95% of claims within 60 seconds | Open at 25 at once: missed, with 72 seconds on average and none of 50 claims within 60. Met by the queue, with up to 12 at once. More connections, or a database nearer the product, would shorten it |
| FR-PAY-07: several items on one line | Accepted for now (D-22), and open: the limit counts them at the same price each, so a line can hide an item over the limit, and the claim could be overpaid. Telling the agent to split them changes what the model reads, so it needs a scoring run |
| SEC-13: the agent and the backend share one database user | Open: a user of its own is proposed for the move to the cloud |
| OBS-06: the scoring report isn't saved | Open: G-06 not approved. Rerun `uv run -m scoring` against the backend to see it again |
