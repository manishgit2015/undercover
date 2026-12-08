# Status

The claims pilot in `docs/PLAN.md` is built: all six phases are done.

## Running it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m backend.seed` rebuilds the database from `data/`, putting every claim back in the queue.
- `uv run -m agent` works every waiting claim in queue order and prints each decision, then a count. `uv run -m agent CLM-1001` works one claim. Both use the real model through OpenRouter.
- `uv run -m scoring` scores the decisions in the running backend against the handlers' decisions in `data/evals/decisions.json`. It prints one line per claim, totals by difficulty, and the headline against the targets in `docs/SPEC.md` (NFR-QUAL-01), leaving out manual claims. It exits 1 when a target is missed. Only `scoring/` reads `data/evals/`.
- `uv run -m scoring build-held-out` builds `scoring/held_out.db`, with the held-out claims waiting in place of the queue and none of their decisions. Start the backend on it with `UNDERCOVER_DB=scoring/held_out.db`, run the agent, then score it with `uv run -m scoring --held-out`. Serving held-out claims waits for the engineer's clarification of SEC-03 in `docs/SPEC.md` (plan decision D-03).

- `uv run -m scoring.latency` times 1,000 reads across the read operations against the running backend, and prints the p50 and p95.

## Runbook

What an operator sees when a run goes wrong, and what to do. With the backend running, this command returns a claim stuck in progress to the queue. It keeps the claim's steps and refuses with 409 a claim that isn't in progress:

```powershell
Invoke-RestMethod -Method Post http://localhost:8000/api/claims/CLM-1001/return
```

| Failure | What you see | What to do |
|---|---|---|
| F-01: the backend is down when the agent starts | `uv run -m agent` stops with a connection error before it works any claim, and nothing changes | Start the backend with `npm run dev` and run the agent again |
| F-02: the model provider errors, times out or runs out of credit | `work_queue` reports the claim failed and moves on. The claim stays "In progress" with its steps so far | Check the OpenRouter key and credit, return the claim, then run `uv run -m agent <claim id>` |
| F-03: a claim is stuck in progress | "In progress" on the queue, and no new steps on the claim page | Return the claim, then run the agent on it again |
| F-04: the agent ends without a decision | `work_queue` prints "undecided" for the claim | Read its steps on the claim page to see why, return it, then run the agent on it again |
| F-05: the model loops on tool calls | The run stops after 25 model turns with a model call limit error, and `work_queue` reports the claim failed | Read its steps, return it, then run the agent on it again |

`uv run -m backend.seed` also clears a stuck claim, but it puts every claim back in the queue and clears every decision.

## Non-functional checks

- **Latency (NFR-PERF-02):** on December 8, 2026, against a freshly seeded backend on this Windows machine, two runs of 1,000 reads each gave a p50 of 1.3 to 1.4 ms and a p95 of 1.7 ms. The target is a p95 under 200 ms.
- **Listening addresses (SEC-11):** the backend listens on `127.0.0.1:8000` and the dashboard on `::1:5173` (localhost), checked with `Get-NetTCPConnection`. Vite reports that it isn't exposed to the network.

## Built

- `backend/`: SQLite database seeded from `data/` (never `data/evals/`), at `undercover.db` or the path in `UNDERCOVER_DB`, created on startup when missing. Read operations: `health`, `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `list_handlers`, `list_steps`, `get_instructions`. Workflow operations: `start_claim`, `record_step`, `record_decision`, `pay_claim`, `sign_off_claim`, and `return_claim` for an operator. Each state change is one conditional update, so the loser of two requests at once gets a 409. A claim moves from waiting to in progress to decided, or to waiting for sign-off when an approval pays over the limit in `company.json`. `pay_claim` refuses such a payout with a 403 until a handler signs off, and signing off pays it. The agent's instructions are in `backend/instructions.md`, and `get_instructions` serves them followed by the policy wording. A test checks that every operation follows the API rules.
- `agent/`: `run(claim_id, thread_id)` starts the claim, fetches its instructions from the backend and works the claim with five tools named after backend operations: `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`. The claim's own tools are bound to its id, so the model can't read, decide or pay another claim, and a run stops after 25 model turns. It records every tool call, tool result and message as a step. `work_queue()` runs it on each waiting claim, and reports a failed claim and moves on.
- `dashboard/`: the queue (`/`), with counts by state and a line per claim. A claim in full (`/claims/:claimId`), with its policy, earlier claims, the decision and payment, the agent's steps as it works, and a sign-off form for a held payout. The agent's instructions (`/instructions`), read only. The queue and a claim page refresh every two seconds. Styled to `BRAND.md` in light and dark mode.
- `e2e/`: tests of the three pages, the agent's steps appearing on a claim page, and a handler signing off a held payout. Playwright runs its own backend on port 8001 with `e2e/undercover.db`, and its own dashboard on port 5174, so it can run next to `npm run dev`.

## Last live run

On September 27, 2026, `uv run -m agent` with `openai/gpt-6-luna` worked all 25 claims in 2 minutes 47 seconds: 17 approve, 5 decline and 3 refer. Three approvals were over $1,000 and waited for sign-off (CLM-1003, CLM-1008 and CLM-1011), and every other approval was paid its payout. These decisions have not yet been scored against the handlers' decisions in `data/evals/`.
