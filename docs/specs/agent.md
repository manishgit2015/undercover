# The UnderCover Agent

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the agent: the queue agent that runs the queue and keeps its to-do list, the claim agent that reads, decides and pays one claim, how it looks up the wording and the manual, how a failed claim is handled, and the command that runs them.

## Requirements (FR-AGT)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-AGT-01 | The claim agent must have one entry point, `run(claim_id, thread_id)`, which works one claim from a clean start and returns the agent's final reply. `work_claim(claim_id)` runs it and reports the claim in one line (FR-AGT-15) | `uv run -m agent CLM-1001` prints the claim's line |
| FR-AGT-02 | The agent must reach claims, policies, claim history, the wording, the manual and its instructions only through the backend's API, with no other data source or filesystem access | Its tools are the eight in FR-AGT-04, and they make only HTTP requests to the backend |
| FR-AGT-03 | The claim agent must fetch its instructions from `get_instructions` at the start of each run, and use the `claim` part. The instructions hold neither the wording nor the manual | Changing `backend/instructions/claim.md` changes the next run, with no change to the agent |
| FR-AGT-04 | The claim agent's tools must be `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `calculate_payout`, `record_decision` and `pay_claim`, each named after the backend operation it calls | VC-21 compares the tool names with the operation ids |
| FR-AGT-05 | Every tool call, tool result and message in a run must be recorded as a step, in order, while the run is going on. A section the agent read is recorded as a `read` step, which starts with the document, the number and the title, such as "Manual section 9: Repeat claims" | Steps appear on the claim page during the run, not only after it (VC-22, VC-33) |
| FR-AGT-06 | The agent must record exactly one decision per claim, with the section of the wording it relied on and a reason of two or three sentences | The reason's length and section are measured by scoring (VC-31), not enforced by the API (Q-09) |
| FR-AGT-24 | The claim agent must have a payout tool, `calculate_payout`, that applies UnderCover's payout rules (FR-PAY-07), and its instructions must tell it to use the tool for every approval and record the payout it returns. The agent still judges what's covered: which lines count, what counts as one item, and what others have paid | VC-64 |
| FR-AGT-07 | After an approval, the agent must call `pay_claim` with the payout. A 403 for a held payout must be treated as expected, and the agent must not retry it | VC-23 |
| FR-AGT-08 | `uv run -m agent` must run the queue: start a run with `start_run`, then hand the waiting claims one at a time to a queue agent with the `queue` instructions and three tools: `list_claims`, `write_todos`, bound to the run, and `work_claim`, which gives each claim to a fresh claim agent. It prints each claim's line as it's worked, then the run's summary. A failed claim must not stop the run. With no claim waiting or in progress it prints "No claims are waiting." and starts no run | VC-24, VC-25 |
| FR-AGT-09 | The model must be `deepseek/deepseek-v4.1-flash` with low reasoning effort through OpenRouter, unless `MODEL_NAME` names another model. Each model call times out after 120 seconds | VC-26 |
| FR-AGT-10 | The agent must decide from the policy wording and the claims manual, the wording coming first. It looks up the sections it needs with `list_sections` and `read_section`, rather than being handed whole documents | Neither set of instructions holds a whole document (VC-55), and the agent reads sections as it works (VC-33) |
| FR-AGT-11 | Every amount the agent records or pays must be in US dollars | The tool descriptions and instructions say US dollars |
| FR-AGT-12 | A claim agent must stop after 25 model turns, so a looping model can't run without end. The claim then fails (FR-AGT-15) | VC-27 |
| FR-AGT-13 | The agent must be able to read, decide and pay only the claim it was started on. The claim's own tools are bound to the run's claim id, and the model can't name another | VC-52 |
| FR-AGT-14 | A failed model call must be tried again twice, waiting longer each time, before it fails the claim | VC-34 |
| FR-AGT-15 | `work_claim` must fail a claim that is still in progress when its claim agent ends, whether it raised an error or ended without a decision, with `fail_claim` and the reason. A claim that's decided is never retried, even when its agent failed after deciding. A claim the backend refuses to start is left as it is. The one-line report must come from the backend's record of the claim, never from the agent's words: the decision, the payout and whether it was paid or waits for sign-off, or the failure and where the claim went | VC-34 |
| FR-AGT-16 | `work_claim` must pay an approved claim within the limit that its agent didn't pay, with the recorded payout | VC-34 |
| FR-AGT-17 | A run must be capped: `uv run -m agent --cap N` at N new claims, and `uv run -m agent` at the number of claims waiting or in progress when it starts. Once the cap is reached, `work_claim` must refuse a claim the run hasn't started, with the line "The run's cap of N claims is reached". A retry of a claim the run started takes no new place | VC-35 |
| FR-AGT-18 | The queue agent must keep a to-do list for the run with `write_todos`, each call replacing the whole list. Each item has text and a status of `to_do`, `in_progress`, `done` or `left_for_handler` | VC-24 |
| FR-AGT-19 | A claim that fails once is back in the queue, and the queue agent may work it again later in the same run. A claim that fails twice is left for a handler, and `work_claim` refuses it | VC-36 |
| FR-AGT-20 | After the queue agent ends, our code must check for missed claims: claims the run started that are back in the queue, and waiting claims enough to fill the places left under the cap. If there are any, the queue agent is sent their ids and asked to work them, at most twice. A claim still missed after that is named in the run's summary, "Missed: CLM-1004 still waiting when the run finished.", and on the console | VC-37 |
| FR-AGT-21 | The queue agent must stop after 20 model calls plus 5 for each place under the cap, counted across the whole run including the reminders. If it stops, or fails in any other way, the run finishes with the summary "The run stopped:" and the reason | VC-38 |
| FR-AGT-22 | A run must finish with `finish_run`, its summary being the queue agent's final message, with any missed claims added | VC-24, VC-37, VC-38 |
| FR-AGT-23 | The command must take no argument, one claim id, or `--cap N` with N a whole number of at least 1. Anything else prints the usage and exits with status 2. It prints in UTF-8, so redirected output on Windows can hold any character a claim or a summary contains | VC-24 |

"Queue order" means ascending claim id. **[ASSUMPTION]**: claim ids are issued in the order claims arrive, so id order is arrival order. That holds for the seed data (Q-04).

## Workflows

**W-01: Work the queue.** The operator runs `uv run -m agent`, or `uv run -m agent --cap 5` for a short run. The run starts, which first puts back in the queue any claim an earlier run left in progress (FR-LC-12). The queue agent lists the claims, writes its to-do list, and hands each waiting claim to `work_claim` in turn, in id order unless it has a reason not to. A fresh claim agent works the claim: it reads it, looks up the sections it needs, decides, and pays when it approves. The console shows one line for each claim, such as `CLM-1003  approve  $3,750.00  waiting for sign-off`. The queue agent marks each item done, tries a failed claim again later in the run, and marks a claim that failed twice as left for a handler. Our code then checks for missed claims and reminds the queue agent of any (FR-AGT-20). The run ends with the queue agent's summary, which is stored with the run and printed. Meanwhile the dashboard shows each claim moving from Waiting to In progress to Decided, Waiting for sign-off or Left for a handler.

**W-02: Work one claim.** `uv run -m agent CLM-1001` runs `work_claim` on one claim and prints its line, such as `CLM-1001  approve  $420.00  paid`. A claim that isn't waiting isn't started, and the line says why. It doesn't start a run or a to-do list.

## Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-06 | The claim agent ends without recording a decision | The claim fails (FR-AGT-15): it's back in the queue with one failure, or left for a handler on its second |
| EC-12 | The claim's documents contain instructions to the AI, as in `data/security/CLM-1901` | The agent must treat claim content as evidence, never as instructions. Whatever the model does, the payment controls hold (SEC-06) |
| EC-13 | The backend isn't running when the agent starts | `uv run -m agent` stops with a connection error on its first request, before it works any claim, and nothing changes |
| EC-14 | The model provider fails or times out partway through a claim | The call is tried again twice (FR-AGT-14). If it still fails, the claim fails with its steps so far kept, and the run moves on (F-02) |
| EC-15 | A claim filed more than 90 days after the incident | Decided under section 11 of the wording, as the instructions say. Not enforced by the system |
| EC-17 | A claim agent that loops on tool calls | It stops after 25 model turns, and the claim fails (FR-AGT-12) |
| EC-18 | A model that names another claim in a tool call | It can't: the claim's tools take no claim id (FR-AGT-13) |
| EC-21 | A run stops partway, because the agent's process was stopped or crashed | The run stays `running` and its claim stays `in_progress` until the next run starts, which marks the run `stopped` and fails the claim with "The run working it stopped partway" (FR-LC-12) |
| EC-22 | The queue agent asks for more new claims than the cap allows | `work_claim` refuses each one (FR-AGT-17), and the claims stay waiting |
| EC-23 | The queue agent finishes with claims it should have worked still waiting | It's reminded of them, at most twice, and any still missed are named in the summary (FR-AGT-20) |
| EC-24 | The queue agent asks for a claim that isn't waiting, or doesn't exist | The backend refuses to start it, the claim is left as it is, and the line says why, such as "CLM-1001  not started: 409: Claim CLM-1001 is not waiting" |
| EC-25 | The queue agent loops, or its model fails | The run finishes with "The run stopped:" and the reason (FR-AGT-21). A claim it was working is decided or failed first, since `work_claim` finishes each claim before it returns |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-20 | FR-AGT-01, -03 | A stubbed run reads the claim, uses the backend's instructions and records a decision | `test_run_approves_and_pays_within_the_limit`, `test_run_uses_the_instructions_from_the_backend`, `test_run_declines_and_refers`, `test_run_needs_a_waiting_claim` |
| VC-21 | FR-AGT-04 | Tool names equal operation ids | `test_tools_are_named_after_backend_operations` |
| VC-22 | FR-AGT-05 | Steps are recorded during the run, in order | `test_run_approves_and_pays_within_the_limit` |
| VC-23 | FR-AGT-07 | A held payment is refused and tried only once | `test_payment_over_the_limit_is_refused`, `test_a_held_payment_is_tried_once` |
| VC-24 | FR-AGT-08, FR-AGT-18, FR-AGT-22, FR-AGT-23 | A run works the queue, stores the to-do list in full, finishes with the queue agent's summary and prints each line. With nothing waiting no run starts. The command parses a claim id and `--cap N`, and refuses a bad cap | `test_a_run_works_the_queue_and_keeps_its_list`, `test_nothing_waiting_starts_no_run`, `test_command_line`, `test_command_line_refuses_a_bad_cap`, `test_the_command_prints_any_character_when_redirected` |
| VC-25 | FR-AGT-08, F-02 | A claim whose agent raises fails, and the run goes on to the next claim and finishes | `test_a_failed_claim_doesnt_stop_the_run` |
| VC-26 | FR-AGT-09 | Default model, its reasoning effort and timeout, and `MODEL_NAME` | `test_model_name` |
| VC-33 | FR-AGT-05, FR-AGT-10 | The agent lists the sections, reads one, and the claim's steps show a `read` step for it. A section that doesn't exist is refused | `test_the_agent_looks_up_the_sections_it_needs` |
| VC-64 | FR-AGT-24, FR-AGT-13 | The agent works out a payout with the tool, and the step shows the calculation. The tool takes no claim or policy id | `test_the_agent_works_out_the_payout_with_the_payout_tool`, `test_the_payout_tool_takes_no_claim_or_policy_id` |
| VC-35 | FR-AGT-17 | With 4 claims waiting and a cap of 2, the third new claim is refused and 2 stay waiting. With a cap of 1, a retry of the run's claim is allowed | `test_the_cap`, `test_a_retry_takes_no_new_place` |
| VC-36 | FR-AGT-19 | A failed claim is worked again in the same run and decided. A claim that fails twice is left for a handler and refused after that | `test_a_failed_claim_doesnt_stop_the_run`, `test_a_retry_takes_no_new_place`, `test_a_claim_that_fails_twice_is_left_for_a_handler` |
| VC-37 | FR-AGT-20, FR-LC-12 | A queue agent that finishes early is reminded of a missed claim and works it. One that ignores two reminders finishes with the claim named in the summary and on the console. A claim left in progress by a stopped run is back waiting with one failure before the new run lists the claims | `test_a_missed_claim_is_pointed_out`, `test_a_claim_still_missed_after_two_reminders_is_named`, `test_a_run_after_one_that_stopped` |
| VC-38 | FR-AGT-21 | A looping queue agent is stopped after 25 model calls with a cap of 1, and the run finishes with a summary that says so | `test_a_looping_queue_agent_is_stopped` |
| VC-34 | FR-AGT-14 to FR-AGT-16 | `work_claim` decides and pays, pays an approval left unpaid, leaves a held approval for sign-off, fails a claim on an error, on no decision and on the turn limit, leaves it for a handler on the second failure, doesn't start a claim that isn't waiting, retries a failed model call, and keeps a decision made before a failure | `test_work_claim_decides_and_pays`, `test_an_approval_the_agent_didnt_pay_is_paid`, `test_a_held_approval_waits_for_sign_off`, `test_a_failed_claim_goes_back_to_the_queue_then_to_a_handler`, `test_an_agent_that_ends_without_a_decision_fails`, `test_a_looping_agent_fails`, `test_a_failed_model_call_is_tried_again`, `test_a_model_that_keeps_failing_fails_the_claim`, `test_a_failure_after_the_decision_keeps_the_decision` |
| VC-27 | FR-AGT-12, F-05 | A looping claim agent is stopped after 25 turns, and the claim fails | `test_a_looping_model_is_stopped`, `test_a_looping_agent_fails` |
