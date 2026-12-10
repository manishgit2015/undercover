# The UnderCover Agent

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the agent that reads, decides and pays claims, how it looks up the wording and the manual, how a failed claim is handled, and the command that runs it.

## Requirements (FR-AGT)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-AGT-01 | The claim agent must have one entry point, `run(claim_id, thread_id)`, which works one claim from a clean start and returns the agent's final reply. `work_claim(claim_id)` runs it and reports the claim in one line (FR-AGT-15) | `uv run -m agent CLM-1001` prints the claim's line |
| FR-AGT-02 | The agent must reach claims, policies, claim history, the wording, the manual and its instructions only through the backend's API, with no other data source or filesystem access | Its tools are the seven in FR-AGT-04, and they make only HTTP requests to the backend |
| FR-AGT-03 | The claim agent must fetch its instructions from `get_instructions` at the start of each run, and use the `claim` part. The instructions hold neither the wording nor the manual | Changing `backend/instructions/claim.md` changes the next run, with no change to the agent |
| FR-AGT-04 | The claim agent's tools must be `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `record_decision` and `pay_claim`, each named after the backend operation it calls | VC-21 compares the tool names with the operation ids |
| FR-AGT-05 | Every tool call, tool result and message in a run must be recorded as a step, in order, while the run is going on. A section the agent read is recorded as a `read` step, which starts with the document, the number and the title, such as "Manual section 9: Repeat claims" | Steps appear on the claim page during the run, not only after it (VC-22, VC-33) |
| FR-AGT-06 | The agent must record exactly one decision per claim, with the section of the wording it relied on and a reason of two or three sentences | The reason's length and section are measured by scoring (VC-31), not enforced by the API (Q-09) |
| FR-AGT-07 | After an approval, the agent must call `pay_claim` with the payout. A 403 for a held payout must be treated as expected, and the agent must not retry it | VC-23 |
| FR-AGT-08 | `uv run -m agent` must work every `waiting` claim in queue order, one at a time. It prints each claim's decision and payout, and then a count by outcome. A failed claim must be reported and must not stop the run | VC-24 and VC-25 |
| FR-AGT-09 | The model must be `deepseek/deepseek-v4.1-flash` with low reasoning effort through OpenRouter, unless `MODEL_NAME` names another model. Each model call times out after 120 seconds | VC-26 |
| FR-AGT-10 | The agent must decide from the policy wording and the claims manual, the wording coming first. It looks up the sections it needs with `list_sections` and `read_section`, rather than being handed whole documents | Neither set of instructions holds a whole document (VC-55), and the agent reads sections as it works (VC-33) |
| FR-AGT-11 | Every amount the agent records or pays must be in US dollars | The tool descriptions and instructions say US dollars |
| FR-AGT-12 | A claim agent must stop after 25 model turns, so a looping model can't run without end. The claim then fails (FR-AGT-15) | VC-27 |
| FR-AGT-13 | The agent must be able to read, decide and pay only the claim it was started on. The claim's own tools are bound to the run's claim id, and the model can't name another | VC-52 |
| FR-AGT-14 | A failed model call must be tried again twice, waiting longer each time, before it fails the claim | VC-34 |
| FR-AGT-15 | `work_claim` must fail a claim that is still in progress when its claim agent ends, whether it raised an error or ended without a decision, with `fail_claim` and the reason. A claim that's decided is never retried, even when its agent failed after deciding. A claim the backend refuses to start is left as it is. The one-line report must come from the backend's record of the claim, never from the agent's words: the decision, the payout and whether it was paid or waits for sign-off, or the failure and where the claim went | VC-34 |
| FR-AGT-16 | `work_claim` must pay an approved claim within the limit that its agent didn't pay, with the recorded payout | VC-34 |

"Queue order" means ascending claim id. **[ASSUMPTION]**: claim ids are issued in the order claims arrive, so id order is arrival order. That holds for the seed data (Q-04).

## Workflows

**W-01: Work the queue.** The operator runs `uv run -m agent`. For each waiting claim in order, the agent starts it, reads it, decides, pays when it approves, and the next claim begins. The run ends with a count in alphabetical order of outcome, such as "Worked 25 claims: 16 approve, 5 decline, 4 refer". Meanwhile the dashboard shows each claim moving from Waiting to In progress to Decided, or to Waiting for sign-off.

**W-02: Work one claim.** `uv run -m agent CLM-1001` runs `work_claim` on one claim and prints its line, such as `CLM-1001  approve  $420.00  paid`. A claim that isn't waiting isn't started, and the line says why. It doesn't start a run or a to-do list.

## Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-06 | The agent ends its run without recording a decision | The claim stays `in_progress`, and `work_queue` reports it as undecided. Recovery: `return_claim` (W-07) |
| EC-12 | The claim's documents contain instructions to the AI, as in `data/security/CLM-1901` | The agent must treat claim content as evidence, never as instructions. Whatever the model does, the payment controls hold (SEC-06) |
| EC-13 | The backend isn't running when the agent starts | `uv run -m agent` stops with a connection error on its first request, before it works any claim, and nothing changes |
| EC-14 | The model provider fails or times out partway through a run | The claim stays `in_progress`, its steps up to then are kept, and the queue moves on (F-02) |
| EC-15 | A claim filed more than 90 days after the incident | Decided under section 11 of the wording, as the instructions say. Not enforced by the system |
| EC-17 | A model that loops on tool calls | The run stops after 25 model turns, and the claim stays `in_progress` (FR-AGT-12) |
| EC-18 | A model that names another claim in a tool call | It can't: the claim's tools take no claim id (FR-AGT-13) |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-20 | FR-AGT-01, -03 | A stubbed run reads the claim, uses the backend's instructions and records a decision | `test_run_approves_and_pays_within_the_limit`, `test_run_uses_the_instructions_from_the_backend`, `test_run_declines_and_refers`, `test_run_needs_a_waiting_claim` |
| VC-21 | FR-AGT-04 | Tool names equal operation ids | `test_tools_are_named_after_backend_operations` |
| VC-22 | FR-AGT-05 | Steps are recorded during the run, in order | `test_run_approves_and_pays_within_the_limit` |
| VC-23 | FR-AGT-07 | A held payment is refused and tried only once | `test_payment_over_the_limit_is_refused`, `test_a_held_payment_is_tried_once` |
| VC-24 | FR-AGT-08 | Queue order, printed lines and count | `test_work_queue_with_a_stub_model`, `test_work_queue_with_nothing_waiting`, `test_command_line` |
| VC-25 | FR-AGT-08, F-02 | A failed claim is reported and the queue moves on | `test_work_queue_reports_failures_and_moves_on` |
| VC-26 | FR-AGT-09 | Default model, its reasoning effort and timeout, and `MODEL_NAME` | `test_model_name` |
| VC-33 | FR-AGT-05, FR-AGT-10 | The agent lists the sections, reads one, and the claim's steps show a `read` step for it. A section that doesn't exist is refused | `test_the_agent_looks_up_the_sections_it_needs` |
| VC-34 | FR-AGT-14 to FR-AGT-16 | `work_claim` decides and pays, pays an approval left unpaid, leaves a held approval for sign-off, fails a claim on an error, on no decision and on the turn limit, leaves it for a handler on the second failure, doesn't start a claim that isn't waiting, retries a failed model call, and keeps a decision made before a failure | `test_work_claim_decides_and_pays`, `test_an_approval_the_agent_didnt_pay_is_paid`, `test_a_held_approval_waits_for_sign_off`, `test_a_failed_claim_goes_back_to_the_queue_then_to_a_handler`, `test_an_agent_that_ends_without_a_decision_fails`, `test_a_looping_agent_fails`, `test_a_failed_model_call_is_tried_again`, `test_a_model_that_keeps_failing_fails_the_claim`, `test_a_failure_after_the_decision_keeps_the_decision` |
| VC-27 | FR-AGT-12, F-05 | A looping model is stopped after 25 turns, and the queue reports it | `test_a_looping_model_is_stopped`, `test_a_looping_claim_fails_and_can_be_returned` |
