# Quality: non-functional requirements, verification and acceptance

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the product's qualities, how it's verified, and when it's acceptable.

## Non-functional requirements

UnderCover hasn't set service levels. Thresholds marked **[PROPOSED]** are sized for a single-machine pilot.

| ID | Quality | Requirement | Measure and latest result |
| --- | --- | --- | --- |
| NFR-QUAL-01 | Accuracy (BN-07) | On the 25-claim queue, the decision kind matches the handler on at least 90% of claims, the payout matches on at least 85%, and no claim the handler declined is approved. The same targets must hold on the 25 held-out claims. Every claim counts, manual ones included, and the report still breaks the results down by difficulty. A claim with no decision, such as one left for a handler, counts as wrong (Q-02). Accepted by the reviewer (Q-01). The business owner hasn't confirmed them | `uv run -m scoring`. **December 28, 2026, on the queue, with version 1 of the configuration: one target missed.** Decision 88%, missed. Payout 88% and none of the declined approved, both met. **On the 25 held-out claims, in two evaluations the same day:** decision 80% and 84%, accuracy 80% and 84%, both missed, and none of the declined approved. **December 27, 2026, on the queue, with GPT-6 Luna: every target missed.** Decision 88%, payout 84%, and one claim the handlers declined was approved. On December 25, 2026, with the model before: decision 92%, payout 92%, none of the declined approved. **On the 25 held-out claims, on December 27:** decision 88%, missed. Payout 88% and none of the declined approved, both met. A second try at the queue's 25, as an evaluation: decision 88%, payout 80%, none of the declined approved. An evaluation allows $1 on a payout (FR-EVAL-10) |
| NFR-QUAL-02 | Straight-through rate | **[PROPOSED]** Report the share of claims decided without referral, with no target until UnderCover sets one | The live run's counts, and each evaluation's straight-through measure. 21 of 25 decided without referral on December 28, 2026, as on December 27 and 25 |
| NFR-PERF-01 | Agent time per claim | **[PROPOSED]** 95% of claims finish within 60 seconds with the default model | From our own records (OBS-04). December 27, 2026: 95% of the queue's 25 claims within 38 seconds, half within 26, and the longest 42. By how many were worked at once: 23 seconds on average with 3, and 36 with 12. The model took 7 to 8 seconds of each. The rest, and the whole difference, is waiting for the backend, whose connections are 4 by design. **Missed with 25 at once:** the 50 claims of two evaluations took 72 seconds on average, and none finished within 60. The evaluations took 89 and 83 seconds in all. On December 28, 2026, a dispatch of all 25 at once took 109 seconds, with 79 for a claim on average, 95% within 88 and none within 60 |
| NFR-PERF-02 | API latency | **[PROPOSED]** 95% of API requests answered within 200 ms on a developer machine with the seeded data, on SQLite. On Supabase the time is recorded, with no target, because each query is a trip over the internet | `uv run -m scoring.latency` (VC-60). December 25, 2026: p95 2.2 ms on SQLite, and 438 ms on Supabase, with a p50 of 146 ms |
| NFR-PERF-03 | Freshness | A step or state change shows on screen within one refresh (2 seconds). **[PROPOSED]**: plus 1 second to render | VC-42, VC-44 |
| NFR-COST-01 | Model spend | **[PROPOSED]** Record the tokens per claim. About $10 is budgeted for the whole course, and `MODEL_NAME=openrouter/free` must still work | From our own records (OBS-04). December 27, 2026: 488,144 tokens and $0.027 for the queue's 25 claims, about 19,500 tokens and $0.001 each. December 28, 2026: 529,774 tokens and $0.028 |
| NFR-CONC-01 | Concurrency | One run at a time against one backend process, with up to 25 claim agents at once in it. Each state change is atomic (FR-LC-09), but a second run would carry on with a claim the first is still working, so it's refused (FR-AGT-29). **[ASSUMPTION]**: runs on two machines at once are out of scope | VC-78, VC-82, VC-84, VC-94 |
| NFR-PORT-01 | Portability | Everything works on Windows and macOS. Package scripts are `uv run` commands or `.mjs` files | `npm run check` |
| NFR-MAINT-01 | Maintainability | 80% test coverage minimum in Python and TypeScript, and ruff, pyright, ESLint, Prettier and tsc all clean | `npm run check`. December 27, 2026: Python 99.20%, TypeScript 100% of statements |
| NFR-A11Y-01 | Accessibility | The dashboard passes the ESLint accessibility rules, and sign-off works from the keyboard alone | ESLint and VC-45 |
| NFR-AVAIL-01 | Availability | No service level. It runs on demand on one machine | Not measured |

## Verification levels

| Level | Tool | What it covers | Rule |
| --- | --- | --- | --- |
| Unit and API | pytest with FastAPI's test client | Every operation, every refusal, the API rules, races | No model calls |
| Agent | pytest with a stub chat model | Tools, steps, the decide-and-pay flow, the dispatcher, the turn limit, the injected claim | No model calls: a stub model (`PROCESS.md`) |
| Scoring | pytest with synthetic labels | The measures, the scoring rules and the report | Checks the numbers on made-up labels, never on the handlers' real ones |
| Dashboard | vitest with Testing Library | Pages, states, errors, sign-off | Mocked `fetch` |
| End to end | Playwright | Signing in, the pages, live steps, sign-off with the mouse and the keyboard, starting a run, the scoreboard, dark mode | Own backend on 8001, own dashboard on 5174 (with `npm run dev` stopped, since Vite allows one dev server for a project), and stand-ins for the agent's service on 8003, Supabase Auth on 8005 and the judge on 8006 |
| Live | A dispatch with the real model | Decisions on the real queue | Run by hand. Costs money |
| Scoring run | `uv run -m scoring` | Accuracy on the queue against `data/evals/` | Run by hand, after a live run |
| Evaluation | The scoreboard | The measures on copies of either labelled set (FR-EVAL-10) | Run by hand, with the real model. Costs money |

`npm run check` and the pre-commit hook run every automated level. The live and scoring runs are by hand. `REVIEW.md` section 9 lists the checks a reviewer reruns.

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-60 | NFR-PERF-02 | 1,000 reads across the operations meet the latency target | `uv run -m scoring.latency`, by hand. The tool itself: `scoring/tests/test_latency.py` |

## Acceptance criteria

The product is acceptable when all of these hold. Each change must keep them holding.

| # | Criterion | Status on December 28, 2026 |
| --- | --- | --- |
| 1 | Every **must** requirement in the area files is met, or has an approved exception in `specs/governance.md` | Met, apart from the **[GAP]**s listed in criterion 9. FR-AGT-06 is measured, not enforced (Q-09): in the last run 24 of 25 reasons had two or three sentences |
| 2 | Every verification case in the area files passes | Met. `npm run check` passes. VC-58 and VC-60 were checked by hand on December 25, 2026, before change `manish-swarm` |
| 3 | `npm run check` passes on Windows and macOS | Met on Windows. Not run on macOS |
| 4 | A dispatch over a freshly seeded queue finishes with every claim decided, waiting for sign-off or left for a handler, and none stuck in progress | Met on December 28, 2026, on Supabase, with 25 claim agents, and on December 27 by a dispatch that was killed partway and the one after it |
| 5 | Scoring reports accuracy on the queue and on the held-out claims, and the results meet NFR-QUAL-01, or the shortfall is accepted in writing by the business owner | **Not met.** On December 28, 2026, with change `manish-improve`, the queue missed one target: decision 88%. The held-out claims missed two: 80% and 84% on the decision and on the accuracy, in two evaluations. Nobody has accepted that shortfall. For change `manish-swarm`, the forward deployed engineer reported on December 27, 2026 that the head of claims operations accepted the shortfall, but it isn't recorded in their own words (`governance.md`). On December 27, 2026 the queue missed every target: decision 88%, payout 84%, and one declined claim approved. The 25 held-out claims missed one: decision 88%. Their payout, 88%, and none of the declined approved met theirs. |
| 6 | Every payout over the limit in the live run waited for sign-off, and none was paid without one | Met on December 28, 2026 |
| 7 | Nothing from `data/evals/` reaches the agent, a step or a claim's operations (VC-53, VC-89, VC-95) | Met. The review of December 27, 2026 found a way to it, through an id written by the model. It's closed, and none of the live runs' 3,837 steps had used it. None of the 9,241 steps of December 28, 2026 held anything of the handlers' decisions |
| 8 | `STATUS.md` describes what's built, how to run it, the runbook, and the last live run's results with its scores | Met |
| 9 | Every **[GAP]** in this specification is closed or listed in `STATUS.md` as a known limit with its disposition | Met. The open gaps: EC-07 and OBS-06 |
