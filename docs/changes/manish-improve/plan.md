# Plan: an improver for the claim agent, and handlers who sign in

| | |
| --- | --- |
| Change | `manish-improve`, from `intent.md` in this folder |
| Written | December 28, 2026, against `manish-swarm` at `b6b2217` |
| Status | **Approved by the forward deployed engineer on December 28, 2026** ("Approve as recommended"): the recommendations in section 2 and the decisions in section 3, with the changes to the documents in sections 6 and 7. All six phases are built |
| Builds on | `manish-swarm` at `b6b2217`, which isn't merged yet and must be merged first (section 2, question 1) |

> SIDENOTE: For consistency with the course, please read `labs/week2day5.ipynb` and build the judge, the configuration's versions and the improver in the same style as the lab. Where the lab and this brief differ, follow the brief. Include this sidenote in your plan too.

The brief asks for this plan in `docs/PLAN_IMPROVE.md`. In this repository that means this file (`AGENTS.md`).

## 1. What gets built

A handler signs in, opens the new Improvement page and starts a round. The improver, a second agent, reads how the current version of the claim agent did, proposes a change and waits. A senior handler approves or rejects it. Our code then evaluates the new version and keeps it or rolls it back by a fixed rule. The improver ends by proposing a better recipe for itself.

| Piece | In short |
| --- | --- |
| Sign-in | Supabase Auth in the dashboard. The backend checks the handler's token on every action |
| Configuration | The claim agent's instructions, model and reasoning effort, in versions. Every run records its version |
| Settings | The approval limit, objectives, noise, tolerance, spending limit and agents at once, changed on a page |
| Judge | Jev grades each of the agent's explanations against the handler's reason, from F to A |
| Improver | `agent/improver.py`, with four tools, which pauses for approval and survives a restart |
| Look | One standard of header, table, status, diff, dialog and empty state on every page |

## 2. Questions for you

"Approve as recommended" accepts every recommendation here and every decision in section 3.

| # | Question | Recommendation |
| --- | --- | --- |
| 1 | **Which commit does this branch start from?** `manish-swarm` is still blocked on the head of claims operations' written acceptance of its scores (RB-14), so it isn't in `manish-main`. This change needs its code | Make `manish-improve` from `manish-swarm` now. The block stops the merge, not the build. `manish-swarm` must still be merged first, and this change is reviewed against it |
| 2 | **Who signs in for the live checks?** The brief has the coding agent use `HANDLER_PASSWORD`. I don't enter passwords into a real sign-in service, and this one is your Supabase project | You sign in, in the browser pane, when I ask: as Dana, as Marcus, then as Dana again. I do the rest. The automated tests sign in by themselves, against a stand-in with made-up passwords |
| 3 | **Which accuracy bar counts?** The brief's objective is the lab's floor of 60%. NFR-QUAL-01 has 90% for decisions and 85% for payouts, which the business owner hasn't confirmed | Keep both. The floor decides what a round may keep, and NFR-QUAL-01 still decides a release. Ask the head of claims operations which bar they want, as Q-18 |
| 4 | **May a proposal name a claim?** The brief tells the improver that it never should. But the evaluation set is the queue's own 25 claims, so a rule about one claim would hand the claim agent its answer | Enforce it in code too: a proposal containing a claim id goes back to the improver, like a model that isn't allowed |
| 5 | **The brief names rules 7, 13 and 14 of `docs/CODE_STANDARDS.md`, which here has six.** | Add the three rules in section 7. You own the wording |

**Expect most changes to be rolled back.** Version 1 already scores about 88% on the held-out claims. The noise on accuracy is 10 points, so a new version counts as more accurate only above 98%. A round is likelier to win on the grade, the cost or the time. Two rounds that both roll back would still be the product working correctly.

## 3. Decisions

### Where I read the brief, or go beyond it

| ID | Decision | Why |
| --- | --- | --- |
| D-01 | The recommendations in section 2 | |
| D-02 | **A diff compares a version with the one it was made from**, not always the number before it | If version 2 is rolled back, version 3 is made from version 1. A diff against version 2 would show changes nobody proposed |
| D-03 | **A stopped round still records what its last calls cost.** The backend refuses everything else from it: a new claim, a step, a decision, a proposal or a verdict | The money is spent either way, and the round's cost should be true |
| D-04 | **One version for each round.** Once a change is approved, a second `propose_change` is refused, and the same goes for a second recipe | Each round records "the version it tried", and approving two would leave the verdict unclear |
| D-05 | **An approved version that's never evaluated is rolled back**, with the reason, when the improver ends or reaches its limit of calls | Nothing approved may stay without a verdict |
| D-06 | **If the first evaluations can't be afforded or are cut short, the round stops**, and says why | Without the current version's scores there's nothing to compare with |
| D-07 | An evaluation in which the judge graded nothing doesn't count toward the three the current version needs, so the next round runs it again | Otherwise one bad minute at the judge would block every later round |
| D-08 | **"Highest cost per claim"** is the highest average of any run on that model, as in the lab. With no run yet, there's nothing to estimate and the evaluation goes ahead. The limit still stops new claims | One unusual claim shouldn't block a round |
| D-09 | **An overall limit of 15 seconds on grading**, besides the brief's 10 seconds a call. Claims not back by then show as not graded | I tested the SDK: its timeout restarts whenever data arrives, so a call with a 1-second timeout took 4 seconds |
| D-10 | The service checks that a round's saved pause exists before it records an approval. If it's gone, the round is stopped and the page says so | Resuming without it doesn't fail. LangGraph starts a new conversation and calls the model |
| D-11 | Every record of who did something keeps the handler's id, and shows their name. This settles Q-15 for sign-offs too | Names can change |
| D-12 | `list_handlers` and `get_instructions` go, since nothing uses them any more | The handler comes from the sign-in, and the instructions from the version |
| D-13 | With `MODEL_NAME` set, the backend serves that model at effort `default` for every version, and shows it as the only one allowed | One place decides it, so the page, the run and the agent agree |
| D-14 | The judge's questions keep the lab's words, with `agent.rationale` split into `agent.reason` and `agent.section` | Our agent records the section in a field of its own |

### How it's built

| ID | Decision | Why, and what I turned down |
| --- | --- | --- |
| D-15 | **The backend owns every rule:** the estimate, the spending limit, the verdict, the diff and who may do what. The agent's service runs the work | AP-1. A rule in the improver's instructions isn't enforced |
| D-16 | **The limit and the stop are conditions on `start_claim` and the other claim operations**, for a round's copies only | The claim agent's graph and tools stay as they are, and no extra trips to the database |
| D-17 | **Each settings change adds a row, and the newest is current.** A round keeps the id of the row it started with | Gives the history, and a round's own settings, with no copying |
| D-18 | **A unique column allows one open round**, not just a check | Two starts at once get one round and one 409 |
| D-19 | A round's working stages are marked stopped when the service starts. A stage that waits for a handler is left alone | As the brief asks: a waiting round survives a restart, and a working one is stopped |
| D-20 | The approval step decides from the proposal alone, never from a request to the backend | LangChain runs that check again on resuming. If the answer had changed, the approval would be lost |
| D-21 | `agent/improver_client.py` is the only module that reaches the scores, and only `agent/improver.py` and the service import it. A test checks this | Keeps the claim agent away from the scores (SEC-03) |
| D-22 | Vite reads the root `.env` only in its default mode. Playwright starts it with `--mode e2e`, and Vitest uses `test` | `npm run check` must never read `.env` |
| D-23 | Tokens must be signed with ES256 or RS256, by this project, for `authenticated`, and be in date | Never accept a shared-secret algorithm. The project signs with ES256, checked today |
| D-24 | The dashboard's own dialog is the browser's `<dialog>`, which holds the focus and closes with Escape | No new library. The tests' browser lacks it, so they add a small stand-in |
| D-25 | The chart is two small charts, accuracy and grade, one above the other | They have different units, and a chart with two scales misleads |

## 4. Design

### Records (`backend/`)

| Table | Holds |
| --- | --- |
| `configurations` | version, instructions, model, effort, reason, the version it was made from, its round, who approved it and when, and whether it was kept |
| `recipes` | version, text, reason, its round, who approved it and when |
| `platform_settings` | one row for each change: every value, the handler and the time |
| `rounds` | stage, thread, settings row, recipe, versions, held-out scores before and after, verdict and why, who started and stopped it, times |
| `proposals` | round, kind, content, reason, approved or rejected, by whom, when, and the reason for a rejection |
| `improver_calls` | each of the improver's model calls: tokens and cost |
| `grades` | for each graded claim: the score, letter, two checks and cost |

`runs` gains `version` and `round_id`, `handlers` gains `email`, and `labels` gains `reason` and `reference`. The current version is the newest one kept. New files: `auth.py`, `configurations.py`, `platform_settings.py`, `judge.py`, `rounds.py`. `evaluations.py` stays the only file that reads the answer key.

### Operations

| For | Operations |
| --- | --- |
| Handlers, signed in | `get_signed_in_handler`, `start_dispatch`, `start_evaluation`, `sign_off_claim` (no longer takes a handler) |
| Handlers who can sign off over the limit | `change_settings`, `start_round`, `stop_round`, `decide_proposal` |
| Pages, reading | `get_settings`, `list_configurations`, `get_configuration_diff`, `list_recipes`, `get_recipe_diff`, `list_rounds`, `get_proposal` |
| The claim agent and dispatcher | `get_current_configuration` and `get_configuration`, which hold no scores |
| The improver and the service | `create_round`, `read_results`, `record_proposal`, `record_proposal_decision`, `begin_evaluations`, `record_verdict`, `record_improver_call`, `finish_round` |

A missing, wrong or expired token gets 401, a handler without the right 403, and 503 when Supabase's keys can't be fetched. The handler is looked up before the operation starts and holds no connection while the agent's service is asked.

**Reading stays open on this machine.** The brief asks for a check on every action, and the agent reads without signing in until Week 3. So the pages need a sign-in, but another program on this computer could still read the API, the handlers' decisions on the scoreboard included. I'll record it as a known limit.

### The improver (`agent/improver.py`)

- A LangChain `create_agent` on Luna at medium effort, with at most 30 model calls a round and `parallel_tool_calls=False`.
- Four tools, named as in the lab: `read_results`, `propose_change`, `run_evaluation` and `propose_recipe`. It has no other, so it can't change a setting, the models, the sets or the judge.
- Its instructions say, as goals, what the claim agent works from and that a change never names a claim. The recipe sits inside them as data.
- `HumanInTheLoopMiddleware` pauses the two propose tools. A saver of its own, on the agent's existing pool of 4 connections, saves every step. Each round has a new thread.
- `run_evaluation` works the three evaluations through the dispatcher, each in a fresh `contextvars.Context`.

### A round

```
start -> first evaluations (only the missing ones of 3) -> improver works
      -> change waits for approval -> evaluations (3) -> verdict
      -> improver works -> recipe waits for approval -> finished
```

A handler can stop it at any point, and the page shows the stage. The service holds the one-run lock only while it works, so dispatches and evaluations can run while a round waits. A refusal names what's running, such as "A dispatch is running" or "The improver is working on round 3".

**The rule.** The backend compares the average of the new version's two held-out runs with the current version's average, by the round's own settings:

1. No grade, a stopped evaluation, or not enough money left: rolled back.
2. Below an objective: rolled back.
3. Any measure worse by more than its tolerance: rolled back.
4. At least one measure better by more than its noise: kept. Otherwise rolled back.

Accuracy and the grade are compared as differences, and cost and time as fractions of the old value.

### Starting values

| | Accuracy | Grade | Cost per claim | Time per claim |
| --- | --- | --- | --- | --- |
| Objective (at least) | 60% | 1.0 | | |
| Noise | 10 points | 0.15 | 15% | 15% |
| Tolerance | 10 points | 0.15 | 100% | 25% |

Other settings: approval limit $1,000, spending limit $0.50 a round, 25 agents at once. The models allowed are the lab's three. The settings go in `data/improvement.json`, the models in `data/models.json`, and the first recipe in `backend/instructions/recipe.md`.

## 5. Phases

Each phase ends with its tests, the specification and `STATUS.md` updated, and a commit through the hook. "Browser" means the browser pane in light and dark mode, because the Playwright MCP server doesn't start here. No phase before the last calls a real model or the judge.

### Phase 1: Sign-in

The dashboard's sign-in page and header, the backend's check, the two handlers who lose the right to sign off, and the stand-in for Supabase Auth. It's first so that every later page is built signed in.

- [x] Dependencies added: `pyjwt[crypto]` and `@supabase/supabase-js`. `uv lock --check`, `npm ls --all` and `npm audit --audit-level=high` pass
- [x] Every handler action is refused with 401 for no token, an expired one, one signed with another key, one for another audience or project, and one signed with HS256, and changes nothing. An unknown email gets 403
- [x] The backend answers 503, not 500, when the keys can't be fetched
- [x] A sign-off records the signed-in handler. Marcus gets 403 for one over the limit, and his page says why he can't
- [x] No response holds a handler's email address
- [x] No page shows without a sign-in, a wrong password says so, the header names the handler, and signing out returns to the sign-in page
- [x] An expired sign-in returns to the sign-in page, not to an error
- [x] End-to-end tests sign in through the stand-in, with the mouse and with the keyboard alone
- [x] `npm run check` passes with `.env` moved away
- [x] `git grep` finds no address, key or password from `.env` in any tracked file. Two exceptions were there before this change: Langfuse's public key and address, in the outputs of `labs/week2day1.ipynb`

### Phase 2: Versions and settings

- [x] A fresh seed has version 1 of the configuration, equal to `claim.md` with Luna at low, version 1 of the recipe and the starting settings
- [x] A dispatch and an evaluation record their version, and the claim agent works with that version's instructions, model and effort
- [x] No effort is recorded as `default`, and Luna's own `none` stays `none`
- [x] With `MODEL_NAME` set, the only model allowed is that one, at `default` and a price of 0
- [x] What the claim agent fetches holds no score, and it still can't reach the scores or the handlers' decisions
- [x] A new approval limit applies to the next decision. A claim already held stays held
- [x] A settings change records who and when. Marcus gets 403, and a value out of range 422. Nothing changes in either case
- [x] The Configuration page replaces Instructions, with the current version, every version and a diff
- [x] The Settings page shows every value, the models with their efforts and prices, and asks for confirmation. Marcus sees it read only, with the reason
- [x] The appearance switches between light, dark and the computer's setting, and is remembered with no flash on loading
- [x] A claim still makes at most 60 trips to the database (VC-81)
- [x] Browser: both pages

### Phase 3: The judge

- [x] The letter is the most likely level, not the rounded score: a stub with a score of 1.9 whose most likely level is A shows A
- [x] An undecided claim gets F without a call. A failed call shows as not graded and is left out of the average. A run with nothing graded has no grade
- [x] 25 claims are graded at once, with no retries. With a judge that never answers, and one that sends a byte at a time, finishing takes under 20 seconds
- [x] No database connection is held while the judge works
- [x] The judge's cost is recorded apart from the claim agent's
- [x] The held-out claims' reasons appear in no response, step, prompt to an agent, or log
- [x] The scoreboard shows the average grade, and an evaluation each claim's grade and both checks
- [x] With `MODEL_NAME` set, the judge isn't called
- [x] Browser: both pages

### Phase 4: The improver and its rounds

Backend rules first, then the improver and the service. A stub model and a stub judge throughout.

- [x] The rule: one version kept and one rolled back with measures worked out by hand, each measure at its exact boundary and just past it, and a version with no grade rolled back
- [x] A version's scores count only the whole-set evaluations that rounds ran, not the scoreboard's or the tiny five
- [x] The first evaluations run only what's missing: 3, then 0 for the next round
- [x] `read_results` holds everything the brief lists. With every held-out label changed, only the scores in it change
- [x] A proposal changes nothing until it's approved. A rejection's reason reaches the improver, which proposes again
- [x] A model that isn't allowed, an effort that isn't, and a claim id each go back to the improver, and no handler sees the proposal
- [x] An approval during a dispatch is refused with what's running, and records nothing. A dispatch runs while a round waits
- [x] The estimate matches one worked out by hand, for a model with runs and for one with none, which is scaled by the larger price ratio
- [x] The improver's tools are exactly its four, and none can change a setting, the models allowed, the sets or the judge
- [x] A round in which the improver proposes nothing finishes with no version tried
- [x] An evaluation over the round's limit is refused, and the version rolled back. One cut short shows as stopped
- [x] A round stopped at each stage leaves the current version alone before the verdict, and keeps it after. After a stop, no claim starts, no model is called, and another run can start once the work in hand ends
- [x] A round keeps its settings when they change
- [x] A waiting round survives a restart of the service, with its approval working. A working one is stopped. One whose saved progress is gone is stopped, with no model call
- [x] Two starts at once give one round. The same approval sent twice, and two at once, count once
- [x] The improver stops after 30 model calls in a round, counted across its pauses, and never makes two proposals in one reply
- [x] The round's cost adds up the improver, its evaluations and the judge
- [x] Marcus is refused a start, a stop, an approval and a rejection
- [x] The improver's traces share one Langfuse session, and its claims carry the round's tag

How it differs from the design in section 4, which the engineer accepted on December 28, 2026, with nothing changed in what a handler or the improver may do:

- **D-20:** every proposal pauses, and the service then puts it to the backend. If the backend refuses it, the service gives the improver the reason and no handler sees it. The middleware's own check isn't used at all, so an approval can't be lost to it.
- A stop goes straight to the backend's record, so it works even when the agent's service is down. The improver finds out before its next model call.
- `record_proposal` became `propose_change` and `propose_recipe`, and `record_verdict` became `record_scores`. The rounds' operations are in `backend/improving.py` and the rule in `backend/rule.py`, to keep each file to one job. `create_round_evaluation`, `get_round`, `list_version_scores` and `abandon_round` are new.

### Phase 5: The Improvement page

- [x] The page follows a round through every stage without a reload, with "1 of 3" for the evaluations
- [x] A waiting change shows its diff, the model and effort before and after, and the reason. Approving asks first, and rejecting needs a reason
- [x] The rounds show everything the brief lists, newest first, and the chart shows each version's held-out accuracy and grade
- [x] One diff component serves versions, recipes and proposals, with a sign as well as a color
- [x] Marcus sees what he can't do, and why
- [x] Typing a rejection's reason isn't disturbed by the page refreshing
- [x] End to end: sign in, approve a proposal played out through the API, change a setting and switch the theme
- [x] Browser: every stage

### Phase 6: The look, the documents and the live runs

- [x] Every page has the same header, spacing, buttons and tables, and loading, empty and error states that say what to do next
- [x] Nothing on the existing pages works differently, apart from the sign-off. Their tests pass with only the sign-in added, except that the sign-off's now expects the date as well as the time
- [x] The documents in section 6 describe the product as built
- [x] `npm run check` passes with `.env` moved away. Its three parts ran side by side
- [x] **Live, after one reseed.** You sign in as Dana. Two rounds: the first proposal rejected with a reason, the next approved, and the rest approved
- [x] The rounds show their scores, verdicts and costs, the Configuration page its versions, and Langfuse's API one session for each round
- [x] Report how far version 1's two held-out runs differed on each measure, beside its noise and tolerance
- [x] A dispatch with 25 agents on the current version, then `uv run -m scoring`, which costs nothing
- [x] You sign in as Marcus, who can't sign off a held payout or change a setting. Then as Dana, and the same payout is signed off and paid
- [x] At most 12 database connections, and nothing from the held-out answer key in any step or prompt
- [x] Screenshots of every page in both modes. A fresh subagent reviews them once as a senior product designer, and I fix what it finds. Section 9 says what it found and what I left
- [x] Report what the live checks spent
- [x] Then, when you ask: the independent review, its fixes and `docs/IMPROVE.md`

**Cost.** About $0.40 for the live runs: two rounds of about $0.10 each, about $0.08 for version 1's first evaluations, $0.03 for the dispatch, and room for a dearer version. The brief's ceiling is $1. The key's limit is $2 a day. Any further paid run needs your word.

## 6. What changes in the documents

The brief changes several approved requirements, so approving this plan approves these:

| Now | After |
| --- | --- |
| BN-11, SEC-08, ADR-05: the instructions can be read, never changed | They change only through a proposal that a handler approved. The wording and the manual still can't |
| BN-14, SEC-03: the handlers' decisions never reach the agent | They never reach the **claim agent**. The improver reads the evaluation set's, and only scores from the held-out set |
| FR-EVAL-05: held-out claims are scored only once a change is finished | Rounds score them too, and show the improver only the totals |
| BN-12, FR-DATA-04: the limit is in `company.json` | It starts there, and is then a setting |
| OOS-02, Q-05, A-04: no sign-in | Handlers sign in. Reading the API doesn't need it until Week 3 |
| BN-22: the default model is Luna | It's version 1's model, and a round may change it |
| Q-15: open | Settled: the handler's id is kept |

- **New area file:** `docs/specs/improvement.md`, for the versions, the judge, the rounds and the improver (`FR-IMP`).
- **New IDs** start at BN-32, FR-AGT-33, FR-PAY-09, FR-UI-15, FR-EVAL-13, FR-DATA-08, SEC-14, NEG-16, VC-97, EC-36, ADR-24, INTG-10, OBS-08, Q-18, W-12 and F-20.
- **Also updated:** every other area file, `SPEC.md`, `TECH_STACK.md`, `PROCESS.md`, `STATUS.md`, the architecture document, `data/README.md` and the table in `AGENTS.md`.

**Protected paths this changes:** `docs/SPEC.md`, `docs/specs/`, `docs/REVIEW.md`, `data/handlers.json`, `data/README.md`, the two new files in `data/`, `backend/instructions/recipe.md`, `pyproject.toml`, `uv.lock`, `package.json` and `package-lock.json`. `claim.md` doesn't change.

**New outside connections:** the backend to Supabase Auth's public keys and to OpenRouter for the judge, and the browser to Supabase Auth. The improver also sends the evaluation set's decisions and reasons to OpenRouter and Langfuse. That's acceptable because the data is invented, and it joins Q-13.

## 7. Proposed wording

**`docs/REVIEW.md`**

- **RB-03:** "A handler's decision from `data/evals/` reaches the claim agent, its prompts or its steps, or the improver sees anything of the held-out set but its scores. Or an API operation that `docs/specs/security.md` doesn't list returns a decision or a score, or code outside `backend/evaluations.py` and `scoring/` reads `data/evals/` or queries the labels"
- **R-SEC-01:** the same rule, worded as a check, and naming `agent/improver_client.py` as the only way from the agent's code to the scores
- **R-RULE-02** adds: "The handler comes from the sign-in, never from the request."
- **R-RULE-03:** "the limit comes from the settings and never from code. It starts from `company.json`"
- **R-API-05:** "no operation changes the policy wording or the manual, and the instructions change only by an approved proposal (SEC-08)"
- **R-UI-02:** "no page offers a way to edit the instructions directly, and an action a handler may not take says why"
- **RB-14** adds: "This covers version 1 as seeded. A version that a round keeps is covered by the round's rule"

**`docs/CODE_STANDARDS.md`**

- **7.** "The claim agent calls the backend only through `agent/tools.py`, and the improver only through `agent/improver_client.py`. The dashboard calls it only through `api.ts`, and Supabase only through `auth.ts`."
- **8.** "Each outside service is called from one module, with its address read once from the environment."
- **9.** "Write an agent's instructions as goals and the facts it needs, not as steps. A recipe is data, and may be steps."

## 8. Risks

| Risk | What I do about it |
| --- | --- |
| A lucky run is kept, since 25 claims are few | Two held-out runs, the noise rule, and a report of how much version 1's own runs differ |
| Repeated rounds slowly fit the held-out set too | The improver sees only totals. I'll record it as a known limit |
| The evaluation set is the queue, so queue scores flatter an improved version | Judge a version by the held-out set. The documents will say so |
| Time per claim depends on the database: about 72 seconds with 25 at once | Same number of agents before and after. If the agents setting changes between rounds, times don't compare, and the page says so |
| A reseed takes the configuration back to version 1, losing what rounds kept | As the brief asks. The runbook will say to copy a kept version into `claim.md`, as a reviewed change |
| The judge's endpoint is in alpha | One module, and a claim it can't grade never fails an evaluation |
| Saving a file in `agent/` restarts the service, which stops a working round | In the runbook. A waiting round survives |
| Scores below NFR-QUAL-01 block this change too (RB-14) | I'll report them as soon as the runs end, so the owner's acceptance can be asked for early |

## 9. Results

**The design review**, December 28, 2026, from 30 screenshots of made-up data. It found one coherent product, and 15 points.

- **Fixed:** the reject and stop buttons no longer look like approval, an evaluation's copy says it's never paid and sits under the scoreboard, every field has a visible edge, decisions and sign-offs show their date, an open round no longer says "No change tried", a handler isn't told twice what they can't do, a diff's line numbers are readable, an evaluation leads with its scores, and the pages say what the held-out claims are.
- **For the engineer to decide**, in `docs/specs/governance.md`: a question before a sign-off, claims that need a handler first in the queue, and the contrast of the brand's Cerulean and Raspberry chips.
- **Left as it is:** the form that starts a dispatch stays usable while one shows as running, because a dispatch that crashed shows as running until the next start. The settings' amounts are typed as plain numbers. The agent's steps keep their tool names, which are optional points.

**The live runs**, December 28, 2026. `live-run.md` in this folder has every figure.

- **Two rounds**, for $0.1712 and $0.0852. Both new versions were rolled back because no measure improved by more than the noise, so version 1 is still in use.
- **Version 1's two held-out runs** differed by 4 points of accuracy (noise 10, tolerance 10), 0.04 of the grade (0.15, 0.15), 2% of the cost per claim (15%, 100%) and **20% of the time per claim (15%, 25%), which is more than its noise** (Q-19).
- **The dispatch with 25 agents** scored 88% on the decision, 88% on the payout and approved none that the handlers declined. The decision misses its target of 90%, so RB-14 holds for this change too.
- **Signing off:** Marcus couldn't, on the page. Dana could, and the payout was paid 3 seconds later. The backend's own refusal of Marcus is covered by tests, not tried live.
- **At most 9 connections**, one Langfuse session for each round, no reason or field of the handlers' decisions in any step, and no held-out claim's id or full reason in what the improver was sent.
- **Spent:** $0.2842, by our records and by OpenRouter's.

**The first review**, December 28, 2026, of commit `c6411c9`: **blocked**, with 11 findings. The engineer asked for F-3 to F-11 to be fixed. Each fix to the code has a test that failed before it, except F-5, whose test was checked by breaking the rule three ways.

| Finding | What was wrong | What changed |
|---|---|---|
| F-1, S0 | The scores miss their targets, and nobody has accepted that (RB-14) | Waits for the head of claims operations |
| F-2, S0 | The record of the live runs isn't accepted (RB-11) | The engineer accepted it after the third review |
| F-3, S0 | An answer that isn't JSON from Supabase's key address gave a 500 | It's a 503, as is any other answer without usable keys |
| F-4, S1 | A version could be kept on one held-out evaluation, when the judge failed on the other | It's rolled back, and the round says why (EC-40) |
| F-5, S1 | No test showed that the rule goes by the held-out claims | A test in which each set improves alone |
| F-6, S1 | A clock a second slow refused every sign-in, and the page didn't say why | 30 seconds are allowed, and the sign-in page says why a sign-in ended |
| F-7, S1 | Documents that contradicted SEC-03 or left out the improver | Corrected |
| F-8, S2 | "Claim 1001" and other ways to write an id passed the check on proposals | They're refused |
| F-9, S2 | A refusal quoted the limit of today, not the one that held the payout | It names the payout, not the limit |
| F-10, S2 | Without Supabase's address the dashboard was blank | The sign-in page says that sign-in isn't set up |
| F-11, S3 | `STATUS.md` and this plan claimed more than `live-run.md` shows | They say what was checked |

**The second review**, the same day, of commit `fc6ca6e`: **blocked**. F-4 to F-11 are settled. F-1 and F-2 still wait for an answer.

| Finding | What was wrong | What changed |
|---|---|---|
| F-3, S0 | A connection reset while the keys are read still gave a 500, and the first fix made a malformed address give one | Both are a 503, with tests that failed before |
| F-12, S0 | The changes to the specification after the first review have no approval (RB-08) | The engineer approved them after the third review |
| F-13, S2 | The new check for a claim's id refused some amounts and years, didn't say what it had matched, and missed a few forms | The refusal quotes what it matched. The third review found that ids in bold or quotes got past the new pattern, so the check now looks for the numbers of the queue's own claims |

**The third review**, the same day, of commit `15a5d5f`: **blocked** by F-1, F-2 and F-12 alone, which waited for an answer. F-3 is settled. It found F-13 partly settled, as above, and a nit, F-14: `STATUS.md` left out the pending points that don't hold the change up. Both were changed after it, so that's still to be reviewed.

**The fourth review**, the same day, of commit `7f24bcb`: **blocked** by F-1 alone, the scores. F-2 and F-12 to F-14 are settled. Two small findings were fixed after it, so they're still to be reviewed:

| Finding | What was wrong | What changed |
|---|---|---|
| F-15, S2 | A list of claim numbers with no spaces, such as "1001,1002", got past the check on proposals | A comma belongs to a number only where it separates thousands |
| F-16, S3 | A comment said that the improver never sees any other claim's number, but a reason can mention a customer's earlier claim | It says what holds: the improver isn't sent a held-out claim's number |

**Improving the harness** (`docs/IMPROVE.md`), December 28, 2026:

- **The figures:** the stored runs were read again and compared with `live-run.md`. They agree, on every evaluation, both rounds and the dispatch. OpenRouter's count read $0.2835 straight after the runs and $0.2842 later, which is the figure recorded.
- **What went wrong twice:** a fix that covered only the examples in the review's finding. The key check (F-3) and the check for a claim's id (F-8, F-13) each needed another review. `AGENTS.md` now says to fix the whole kind of fault.
- **What cost a review:** the engineer's approvals were asked for after the reviews, and recording them made another commit. `docs/IMPROVE.md` now asks for them before the last review.
- No protected path needed new wording.
