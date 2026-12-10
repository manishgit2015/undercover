# Operations: failure handling, observability and deployment

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers what fails and how to recover, what's recorded, and how the product is run.

## Failure handling

The runbook in `STATUS.md` tells the operator what to do for F-01 to F-05.

| ID | Failure | Detection | System behavior | Recovery |
| --- | --- | --- | --- | --- |
| F-01 | The backend is down when the agent starts | Connection error | `uv run -m agent` stops on its first request, before it works any claim. Nothing changes | Start the backend and run again |
| F-02 | The model provider errors, times out or runs out of credit | Exception from the model client | The claim stays `in_progress` with its steps so far. `work_queue` reports it and moves on | Return the claim (F-03) and run it again |
| F-03 | A claim is stuck `in_progress` | Shown as "In progress" with no new steps | It stays in progress | `return_claim` moves it back to `waiting` with its steps (FR-LC-08) |
| F-04 | The agent ends without a decision | `work_queue` prints "undecided" | The claim stays `in_progress` | F-03 |
| F-05 | The model loops on tool calls | The run fails with a model call limit error after 25 turns | The claim stays `in_progress`, and `work_queue` reports it failed | F-03 |
| F-06 | A refused tool call (403, 409, 422) | The tool result says "Refused with status ..." | The model reads the reason and carries on. A 403 on pay is expected (FR-AGT-07) | None needed |
| F-07 | Two requests change the same claim at once | One gets 409 | Exactly one change happens (FR-LC-09) | None needed |
| F-08 | The database file is deleted while the backend runs | Requests fail with 500 | No silent re-creation mid-run | Restart the backend, which reseeds |
| F-09 | A seed file is malformed | The seed raises | Invalid JSON is read before the old store is deleted, so the old store survives. **[GAP]** A record missing a field fails after the old store is deleted, which leaves an empty store. **[PROPOSED]**: build the new store under a temporary name and swap it in when complete | Fix the file and reseed |
| F-10 | The dashboard can't reach the backend | The fetch fails | The page shows an error and keeps the last data shown. Refreshing carries on | Start the backend |

## Observability

There's no log aggregation, metrics or tracing system, and none is required for a local pilot. The store is the audit trail: each claim's thread id, steps, decision and payment, all with UTC times.

| ID | Requirement | Status |
| --- | --- | --- |
| OBS-01 | Every agent action on a claim must be recorded as a step with its kind, content and time, under the run's thread id | Built |
| OBS-02 | Every decision and payment must record when it happened, and every sign-off who did it | Built. `signed_off_by` holds the handler's name. **[PROPOSED]**: store the handler id as well, since names can change (Q-15) |
| OBS-03 | `work_queue` must print one line per claim and a final count | Built |
| OBS-04 | **[PROPOSED]** Each run should record its model, its time taken and its token use per claim, so NFR-PERF-01 and NFR-COST-01 can be measured | **[GAP]** Not built |
| OBS-05 | The backend must log each request's method, path, status and time | uvicorn's access log |
| OBS-06 | **[PROPOSED]** The scoring run should save its report with the model, the instructions' git commit and the date, so results can be compared over time | **[GAP]** Not built. The report is printed only |

## Deployment and operations

The product runs on a developer's machine. Nothing is deployed (OOS-06).

| ID | Requirement |
| --- | --- |
| OPS-01 | `uv sync` and `npm install` install everything, including the pre-commit hook (`PROCESS.md`) |
| OPS-02 | `npm run dev` starts the backend on 8000 and the dashboard on 5173 |
| OPS-03 | `uv run -m backend.seed` resets the product. It destroys every decision, payment and step, so it's an operator action, never automatic |
| OPS-04 | `.env` holds `OPENROUTER_API_KEY` and optionally `MODEL_NAME`. It isn't in git |
| OPS-05 | `STATUS.md` must list every command and be kept current with each change |
| OPS-06 | `STATUS.md` must have a runbook for F-01 to F-05: what the operator sees and what to do |
| OPS-07 | **[PROPOSED]** Before a live queue run: reseed, confirm the backend is healthy (`GET /api/health`), confirm credit with the model provider, and keep the run's console output |

**Rollback.** Changes are git commits, so rolling back means checking out the previous commit and reseeding. Changes to the instructions are file changes too, and roll back the same way. There's no data migration: the store is rebuilt from `data/`.
