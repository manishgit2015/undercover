# Operations: failure handling, observability and deployment

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers what fails and how to recover, what's recorded, and how the product is run.

## Failure handling

The runbook in `STATUS.md` tells the operator what to do for F-01 to F-05.

| ID | Failure | Detection | System behavior | Recovery |
| --- | --- | --- | --- | --- |
| F-01 | The backend is down when the agent starts | Connection error | `uv run -m agent` stops on its first request, before it works any claim. Nothing changes | Start the backend and run again |
| F-02 | The model provider errors, times out or runs out of credit | Exception from the model client, after a 120-second timeout and two retries | The claim fails with its steps so far: back in the queue with one failure, or left for a handler on its second. The line says so, and the run moves on | The queue agent tries it again later in the run. For a claim left for a handler, check the key and credit, then a handler deals with it |
| F-03 | A claim is stuck `in_progress`, or approved and unpaid, because a run stopped partway | No new steps, and the run is still shown as running | It stays as it is until the next run starts, which carries on with it from its last saved step, with no failure counted (FR-AGT-26) | Start the next run, or run `uv run -m agent` on the claim. Either is refused while another agent command is running (FR-AGT-29) |
| F-04 | The claim agent ends without a decision | The line says "failed once, back in the queue: The agent ended without a decision" | The claim fails, as in F-02 | As F-02. Read its steps on the claim page to see why |
| F-05 | A claim agent loops on tool calls | It stops after 30 model calls, with "TooManyModelCalls" | The claim fails, as in F-02 | As F-04 |
| F-11 | The queue agent loops, or its model fails | The run's summary starts "The run stopped:" | The run finishes. Each claim it handed out is already decided or failed | Read the summary, then start another run for the claims still waiting |
| F-12 | The queue agent misses claims it should have worked | The summary and the console say "Missed:" and name them | It's reminded twice first (FR-AGT-20) | Start another run for them |
| F-13 | A claim fails twice | "Left for a handler" on the queue, with the failure on the claim page | It isn't worked again | A handler decides it outside the product |
| F-14 | The agent's service is down when a handler signs off | The claim page keeps saying "The agent is paying the claim.", and the backend logs a warning | The sign-off stands and nothing is paid (FR-PAY-08) | Start the service with `npm run dev`. It pays the claim when it starts, and so does the next run |
| F-06 | A refused tool call (403, 409, 422) | The tool result says "Refused with status ..." | The model reads the reason and carries on. The claim agent's model can't pay (FR-AGT-07) | None needed |
| F-07 | Two requests change the same claim at once | One gets 409, or the claim as it stands when it asked for the same thing | Exactly one change happens (FR-LC-09) | None needed |
| F-08 | The SQLite file or the `undercover` schema is deleted while the backend runs | Requests fail with 500 | No silent re-creation mid-run | Restart the backend, which reseeds |
| F-15 | Supabase can't be reached, for example because a free project paused after a week without use | Requests fail with 500 after up to 10 seconds, and the dashboard shows an error | Nothing changes | Restore the project from Supabase's dashboard, then refresh |
| F-16 | The backend refuses to fail or pay a claim when its agent ends, or takes over 30 seconds to answer | The claim's line says "not confirmed", with the reason | The run goes on. The claim is as the backend last recorded it, and the next run works it again if it's still waiting or in progress, or pays it if it's approved, not held and not paid (FR-AGT-15, FR-AGT-26) | Look at the claim on the dashboard, which shows what was recorded. If the line repeats in each run, return the claim to the queue with `return_claim`, or reseed if it has a decision |
| F-09 | A seed file is malformed, or the seed fails partway | The seed raises | Every record is checked first, and the store is replaced in one transaction, so the old store survives (VC-67) | Fix the file and reseed |
| F-10 | The dashboard can't reach the backend | The fetch fails | The page shows an error and keeps the last data shown. Refreshing carries on | Start the backend |

## Observability

There's no log aggregation or metrics system, and none is required for a local pilot. The agent's work is traced in Langfuse when its keys are set. The store is the audit trail: each claim's thread id, steps, decision and payment, all with UTC times.

| ID | Requirement | Status |
| --- | --- | --- |
| OBS-01 | Every agent action on a claim must be recorded as a step with its kind, content and time, under the run's thread id | Built |
| OBS-02 | Every decision and payment must record when it happened, and every sign-off who did it and when | Built. `signed_off_by` holds the handler's name and `signed_off_at` the time. **[PROPOSED]**: store the handler id as well, since names can change (Q-15) |
| OBS-03 | A run must print one line per claim as it's worked, then the summary, and store its cap, model, to-do list and summary (FR-AGT-08, FR-AGT-22) | Built |
| OBS-07 | The agent's work on each claim must be traced in Langfuse when `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set, and never otherwise. All the work on a claim's thread goes in one session, named `<claim id>-<thread id>`, and each piece of work is a trace of its own. Traces are sent once the piece of work is done | Built (VC-65). The queue agent isn't traced |
| OBS-04 | **[PROPOSED]** Each run should record its model, its time taken and its token use per claim, so NFR-PERF-01 and NFR-COST-01 can be measured without Langfuse | **[GAP]** Not built in our own records. The traces give all three when Langfuse's keys are set (OBS-07) |
| OBS-05 | The backend must log each request's method, path, status and time | uvicorn's access log |
| OBS-06 | **[PROPOSED]** The scoring run should save its report with the model, the instructions' git commit and the date, so results can be compared over time | **[GAP]** Not built. The report is printed only |

## Deployment and operations

The product runs on a developer's machine. Nothing is deployed (OOS-06).

| ID | Requirement |
| --- | --- |
| OPS-01 | `uv sync` and `npm install` install everything, including the pre-commit hook (`PROCESS.md`) |
| OPS-02 | `npm run dev` starts the backend on 8000, the agent's service on 8002 and the dashboard on 5173. `uv run -m agent`, with `--cap N` for a short run, runs the queue against that backend |
| OPS-03 | `npm run seed` resets the product on Supabase, and `uv run -m backend.seed` the SQLite file. It destroys every decision, payment and step, so it's an operator action, never automatic |
| OPS-04 | `.env` holds `OPENROUTER_API_KEY`, and optionally `DATABASE_URL` for Supabase, `MODEL_NAME` and Langfuse's keys. It isn't in git. `npm run dev` and `npm run seed` pass it to the backend and the agent's service, which load nothing themselves. `uv run -m agent` loads it when it starts, and importing the agent's modules never does, so the tests can't reach a real service |
| OPS-05 | `STATUS.md` must list every command and be kept current with each change |
| OPS-06 | `STATUS.md` must have a runbook for F-01 to F-05 and F-11 to F-15: what the operator sees and what to do |
| OPS-07 | **[PROPOSED]** Before a live queue run: reseed, confirm the backend is healthy (`GET /api/health`), confirm credit with the model provider, try a short run with `--cap 5` first, and keep the run's console output |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-65 | OBS-07, OPS-04 | With no keys, nothing is traced. With them, each piece of work gets its own handler, in the claim's session, and is sent when it's done. Importing the agent loads no settings | `test_nothing_is_traced_without_the_keys`, `test_the_keys_turn_tracing_on`, `test_a_claims_work_is_one_session`, `test_importing_the_agent_loads_no_settings` |

**Rollback.** Changes are git commits, so rolling back means checking out the previous commit and reseeding. Changes to the instructions are file changes too, and roll back the same way. There's no data migration: the store is rebuilt from `data/`.
