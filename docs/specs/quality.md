# Quality: non-functional requirements, verification and acceptance

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the product's qualities, how it's verified, and when it's acceptable.

## Non-functional requirements

UnderCover hasn't set service levels. Thresholds marked **[PROPOSED]** are sized for a single-machine pilot.

| ID | Quality | Requirement | Measure and latest result |
| --- | --- | --- | --- |
| NFR-QUAL-01 | Accuracy (BN-07) | On the 25-claim queue, the decision kind matches the handler on at least 90% of claims, the payout matches on at least 85%, and no claim the handler declined is approved. The same targets must hold on the 25 held-out claims. Every claim counts, manual ones included, and the report still breaks the results down by difficulty. A claim with no decision, such as one left for a handler, counts as wrong (Q-02). Accepted by the reviewer (Q-01). The business owner hasn't confirmed them | `uv run -m scoring`. December 25, 2026, on the queue: decision 92%, payout 92%, none of the declined approved. The held-out claims can be scored by an evaluation, and haven't been yet |
| NFR-QUAL-02 | Straight-through rate | **[PROPOSED]** Report the share of claims decided without referral, with no target until UnderCover sets one | The live run's counts. December 25, 2026: 21 of 25 decided without referral |
| NFR-PERF-01 | Agent time per claim | **[PROPOSED]** 95% of claims finish within 60 seconds with the default model | From the traces in Langfuse (OBS-07). December 25, 2026: 95% of the 25 claims within 53 seconds, half within 46, and the longest 61 |
| NFR-PERF-02 | API latency | **[PROPOSED]** 95% of API requests answered within 200 ms on a developer machine with the seeded data, on SQLite. On Supabase the time is recorded, with no target, because each query is a trip over the internet | `uv run -m scoring.latency` (VC-60). December 25, 2026: p95 2.2 ms on SQLite, and 438 ms on Supabase, with a p50 of 146 ms |
| NFR-PERF-03 | Freshness | A step or state change shows on screen within one refresh (2 seconds). **[PROPOSED]**: plus 1 second to render | VC-42, VC-44 |
| NFR-COST-01 | Model spend | **[PROPOSED]** Record the tokens per claim. About $10 is budgeted for the whole course, and `MODEL_NAME=openrouter/free` must still work | From the traces in Langfuse (OBS-07), without a price in dollars. December 25, 2026: 734,378 tokens for 25 claims, about 29,400 each |
| NFR-CONC-01 | Concurrency | One run at a time against one backend process, with up to 25 claim agents at once in it. Each state change is atomic (FR-LC-09), but a second run would carry on with a claim the first is still working, so it's refused (FR-AGT-29). **[ASSUMPTION]**: runs on two machines at once are out of scope | VC-78, VC-82, VC-84 |
| NFR-PORT-01 | Portability | Everything works on Windows and macOS. Package scripts are `uv run` commands or `.mjs` files | `npm run check` |
| NFR-MAINT-01 | Maintainability | 80% test coverage minimum in Python and TypeScript, and ruff, pyright, ESLint, Prettier and tsc all clean | `npm run check`. December 26, 2026: Python 98.80%, TypeScript 100% of statements |
| NFR-A11Y-01 | Accessibility | The dashboard passes the ESLint accessibility rules, and sign-off works from the keyboard alone | ESLint and VC-45 |
| NFR-AVAIL-01 | Availability | No service level. It runs on demand on one machine | Not measured |

## Verification levels

| Level | Tool | What it covers | Rule |
| --- | --- | --- | --- |
| Unit and API | pytest with FastAPI's test client | Every operation, every refusal, the API rules, races | No model calls |
| Agent | pytest with a stub chat model | Tools, steps, the decide-and-pay flow, the dispatcher, the turn limit, the injected claim | No model calls: a stub model (`PROCESS.md`) |
| Scoring | pytest with synthetic labels | The measures, the scoring rules and the report | Checks the numbers on made-up labels, never on the handlers' real ones |
| Dashboard | vitest with Testing Library | Pages, states, errors, sign-off | Mocked `fetch` |
| End to end | Playwright | The pages, live steps, sign-off with the mouse and the keyboard, starting a run, the scoreboard, dark mode | Own backend on 8001, own dashboard on 5174 (with `npm run dev` stopped, since Vite allows one dev server for a project), and a stand-in for the agent's service on 8003 |
| Live | `uv run -m agent` with the real model | Decisions on the real queue | Run by hand. Costs money |
| Scoring run | `uv run -m scoring` | Accuracy on the queue against `data/evals/` | Run by hand, after a live run |
| Evaluation | The scoreboard | The measures on copies of either labelled set (FR-EVAL-10) | Run by hand, with the real model. Costs money |

`npm run check` and the pre-commit hook run every automated level. The live and scoring runs are by hand. `REVIEW.md` section 9 lists the checks a reviewer reruns.

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-60 | NFR-PERF-02 | 1,000 reads across the operations meet the latency target | `uv run -m scoring.latency`, by hand. The tool itself: `scoring/tests/test_latency.py` |

## Acceptance criteria

The product is acceptable when all of these hold. Each change must keep them holding.

| # | Criterion | Status on December 26, 2026 |
| --- | --- | --- |
| 1 | Every **must** requirement in the area files is met, or has an approved exception in `specs/governance.md` | **Not met for FR-AGT-06:** on December 25, 2026, 10 of 25 reasons had two or three sentences, against 25 of 25 in the pilot. The length is measured, not enforced (Q-09), and nobody has accepted the shortfall yet. Met otherwise, apart from the **[GAP]**s listed in criterion 9 |
| 2 | Every verification case in the area files passes | Met, apart from the length of the reasons in VC-31 (criterion 1). `npm run check` passes. VC-58 and VC-60 were checked by hand on December 25, 2026 |
| 3 | `npm run check` passes on Windows and macOS | Met on Windows. Not run on macOS |
| 4 | A live run of `uv run -m agent` over a freshly seeded queue finishes with every claim decided, waiting for sign-off or left for a handler, and none stuck in progress | Met on December 25, 2026, on Supabase |
| 5 | Scoring reports accuracy on the queue and on the held-out claims, and the results meet NFR-QUAL-01, or the shortfall is accepted in writing by the business owner | Met on the queue on December 25, 2026: decision 92%, payout 92%. The held-out claims haven't been scored yet |
| 6 | Every payout over the limit in the live run waited for sign-off, and none was paid without one | Met on December 25, 2026 |
| 7 | Nothing from `data/evals/` reaches the agent, a step or a claim's operations (VC-53, VC-89) | Met |
| 8 | `STATUS.md` describes what's built, how to run it, the runbook, and the last live run's results with its scores | Met |
| 9 | Every **[GAP]** in this specification is closed or listed in `STATUS.md` as a known limit with its disposition | Met. The open gaps: EC-07, OBS-04 and OBS-06 |
