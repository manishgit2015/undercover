# Operations: failure handling, observability and deployment

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers what fails and how to recover, what's recorded, and how the product is run.

## Failure handling

The runbook in `STATUS.md` tells the operator what to do for F-01 to F-05 and F-13 to F-23. F-11 and F-12 were the queue agent's, and aren't used again.

| ID | Failure | Detection | System behavior | Recovery |
| --- | --- | --- | --- | --- |
| F-01 | The backend is down when the agent starts | Connection error | The command stops on its first request, before it works the claim. The service waits for the backend for half a minute as it starts. Nothing changes | Start the backend and run again |
| F-02 | The model provider refuses a call or runs out of credit | Exception from the model client, after two retries | The claim fails with its steps so far: back in the queue with one failure, or left for a handler on its second. The line says so, and the dispatch moves on | The same dispatch tries it once more. For a claim left for a handler, check the key and credit, then a handler deals with it |
| F-17 | The model provider limits the rate of calls, or times out | `ModelRateLimitError` or `ModelTimeoutError`, after two quick retries. A call times out after 120 seconds | The claim waits and carries on, 4 tries in all (FR-AGT-31). If it's still busy, the line says "left in progress", no failure is counted, and the dispatch moves on | Start another dispatch, which finishes the claims left in progress. If it keeps happening, start it with fewer claim agents |
| F-18 | A start on the dashboard is refused | The page shows the reason, such as "A dispatch is running", "The improver is working on round 3", "The agent is already running", which is the command, or "The agent's service isn't running" | Nothing starts, and nothing is written | Wait for the run or the command to end, or start the service with `npm run dev` |
| F-19 | An evaluation stops partway, because the service was stopped or crashed | It's shown as stopped, with its claims and no measures | Nothing carries it on. The copies it was working keep their saved progress until a reseed, and nothing uses it | Start another evaluation |
| F-20 | Supabase Auth can't be reached, or answers with something that isn't its public keys | The sign-in page says so. For someone already signed in, an action gets "Your sign-in can't be checked just now" (503) once the public keys the backend holds are 5 minutes old | Nothing changes. Claims being worked carry on, since the agent's calls need no sign-in | Check Supabase's status, or restore a paused project (F-15), then try again |
| F-21 | The judge fails, or is slow | The backend's log says which claims weren't graded, with the kind of error and nothing from the claim | Those claims show as not graded and are left out of the average. If none was graded, the evaluation has no grade. It finishes either way, after at most 15 seconds of waiting | Check OpenRouter's status, the key and its credit, then start another evaluation |
| F-22 | A round stops by itself: the improver's model fails after two more tries, the service was restarted while it worked, its saved progress is gone, or the current version couldn't get its first scores | The round shows as stopped, and says why. The service's log has the error | The version in use stays as it was, and a version on trial is rolled back. What it cost is kept | Put right what it names, then start another round. If the spending limit is too low for the first evaluations, raise it in the settings |
| F-23 | A round waits for a handler and nobody decides | The round shows what it's waiting for | Nothing. Dispatches and evaluations run as usual, and only another round can't start | Approve or reject the proposal, or stop the round |
| F-03 | A claim is stuck `in_progress`, or approved and unpaid, because a dispatch stopped partway | No new steps, and the run is still shown as running | It stays as it is until the next dispatch starts, which carries on with it from its last saved step, with no failure counted (FR-AGT-26) | Start the next dispatch, or run `uv run -m agent` on the claim. Either is refused while a run is going (FR-AGT-29) |
| F-04 | The claim agent ends without a decision | The line says "failed once, back in the queue: The agent ended without a decision" | The claim fails, as in F-02 | As F-02. Read its steps on the claim page to see why |
| F-05 | A claim agent loops on tool calls | It stops after 30 model calls, with "TooManyModelCalls" | The claim fails, as in F-02 | As F-04 |
| F-13 | A claim fails twice | "Left for a handler" on the queue, with the failure on the claim page | It isn't worked again | A handler decides it outside the product |
| F-14 | The agent's service is down when a handler signs off | The claim page keeps saying "The agent is paying the claim.", and the backend logs a warning | The sign-off stands and nothing is paid (FR-PAY-08) | Start the service with `npm run dev`. It pays the claim when it starts, and so does the next dispatch |
| F-06 | A refused tool call (403, 409, 422) | The tool result says "Refused with status ..." | The model reads the reason and carries on. The claim agent's model can't pay (FR-AGT-07) | None needed |
| F-07 | Two requests change the same claim at once | One gets 409, or the claim as it stands when it asked for the same thing | Exactly one change happens (FR-LC-09) | None needed |
| F-08 | The SQLite file or the `undercover` schema is deleted while the backend runs | Requests fail with 500 | No silent re-creation mid-run | Restart the backend, which reseeds |
| F-15 | Supabase can't be reached, for example because a free project paused after a week without use | Requests fail with 500 after up to 10 seconds, and the dashboard shows an error | Nothing changes | Restore the project from Supabase's dashboard, then refresh |
| F-16 | The backend refuses to fail or pay a claim when its agent ends, or takes over 30 seconds to answer | The claim's line says "not confirmed", with the reason | The dispatch goes on. The claim is as the backend last recorded it, and the next one works it again if it's still waiting or in progress, or pays it if it's approved, not held and not paid (FR-AGT-15, FR-AGT-26) | Look at the claim on the dashboard, which shows what was recorded. If the line repeats in each dispatch, return the claim to the queue with `return_claim`, or reseed if it has a decision |
| F-09 | A seed file is malformed, or the seed fails partway | The seed raises | Every record is checked first, and the store is replaced in one transaction, so the old store survives (VC-67) | Fix the file and reseed |
| F-10 | The dashboard can't reach the backend | The fetch fails | The page shows an error and keeps the last data shown. Refreshing carries on | Start the backend |

## Observability

There's no log aggregation or metrics system, and none is required for a local pilot. The agent's work is traced in Langfuse when its keys are set. The store is the audit trail: each claim's thread id, steps, decision and payment, all with UTC times.

| ID | Requirement | Status |
| --- | --- | --- |
| OBS-01 | Every agent action on a claim must be recorded as a step with its kind, content and time, under the run's thread id | Built |
| OBS-02 | Every decision and payment must record when it happened, and every sign-off who did it and when | Built. The record holds the handler's id, since names can change (Q-15), and the pages show their name and the time |
| OBS-03 | A dispatch must print one line per claim as each ends, and store its claims, how many claim agents worked at once, its model and its reasoning effort (FR-AGT-08) | Built |
| OBS-07 | The agent's work on each claim must be traced in Langfuse when `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set, and never otherwise. All the work on a claim's thread goes in one session, named `<claim id>-<thread id>`, and each piece of work is a trace of its own. A trace is tagged with its run, such as `dispatch-7` or `evaluation-8`, so a whole run can be found together. Run numbers start again at 1 after a reseed, so a tag can match an older run too: look at the time as well. Traces are sent once the piece of work is done | Built (VC-65, VC-76). The dispatcher has no model, and isn't traced |
| OBS-08 | The improver's work on a round must be traced as the claim agent's is, in one session named `round-<round id>-<thread id>`, with the tag `round-3`. The claims of its evaluations carry that tag beside their run's. Each of its model calls must be in our own records, with its tokens and its cost | Built (VC-108) |
| OBS-04 | The tokens, the cost and the time of the agent's work on each claim must be in our own records, with the run they happened in, so NFR-PERF-01 and NFR-COST-01 can be measured without Langfuse | Built (FR-AGT-30, VC-79) |
| OBS-05 | The backend must log each request's method, path, status and time | uvicorn's access log |
| OBS-06 | **[PROPOSED]** The scoring run should save its report with the model, the instructions' git commit and the date, so results can be compared over time | **[GAP]** Not built. The report is printed only |

## Deployment and operations

The product runs on a developer's machine. Nothing is deployed (OOS-06).

| ID | Requirement |
| --- | --- |
| OPS-01 | `uv sync` and `npm install` install everything, including the pre-commit hook (`PROCESS.md`) |
| OPS-02 | `npm run dev` starts the backend on 8000, the agent's service on 8002 and the dashboard on 5173. The service works the queue (FR-AGT-32), and `uv run -m agent CLM-1001` works one claim against that backend |
| OPS-03 | `npm run seed` resets the product on Supabase, and `uv run -m backend.seed` the SQLite file. It destroys every decision, payment and step, so it's an operator action, never automatic |
| OPS-04 | `.env` holds `OPENROUTER_API_KEY`, for the agent's models and the judge, `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` for signing in, both public, and optionally `DATABASE_URL` for Supabase, `MODEL_NAME` and Langfuse's keys. It isn't in git. Vite reads it for `npm run dev` only, never for the tests. `npm run dev` and `npm run seed` pass it to the backend and the agent's service, which load nothing themselves. `uv run -m agent` loads it when it starts, and importing the agent's modules never does, so the tests can't reach a real service |
| OPS-05 | `STATUS.md` must list every command and be kept current with each change |
| OPS-06 | `STATUS.md` must have a runbook for F-01 to F-05 and F-13 to F-23: what the operator sees and what to do |
| OPS-07 | **[PROPOSED]** Before a live queue run: reseed, confirm the backend is healthy (`GET /api/health`), confirm credit with the model provider, work one claim with `uv run -m agent CLM-1001` first, and keep the service's console output |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-65 | OBS-07, OPS-04 | With no keys, nothing is traced. With them, each piece of work gets its own handler, in the claim's session, and is sent when it's done. Importing the agent loads no settings | `test_nothing_is_traced_without_the_keys`, `test_the_keys_turn_tracing_on`, `test_a_claims_work_is_one_session`, `test_importing_the_agent_loads_no_settings` |

**Rollback.** Changes are git commits, so rolling back means checking out the previous commit and reseeding. The claim agent's instructions start from a file, which rolls back the same way. There's no data migration: the store is rebuilt from `data/`.
