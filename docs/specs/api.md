# API and data contracts

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the backend's API: its rules, its operations, its status codes and its data shapes.

## API rules

- **API-R1**: every operation has an `operation_id`, a one-line docstring and no optional inputs. Every request body field is required. `test_every_operation_follows_the_api_rules` enforces this.
- **API-R2**: paying is a separate operation that takes the amount.
- **API-R3**: errors return `{"detail": "<plain sentence>"}` with the status codes in Status codes below. Validation errors have FastAPI's 422 shape, a list of `type`, `loc` and `msg`, without the value that was refused, because some values can't be written in a reply.
- **API-R4**: amounts are numbers in US dollars. Dates are ISO 8601 (`YYYY-MM-DD`). Times are ISO 8601 UTC to the second. Amounts are rounded to the cent before anything is checked, except a model call's cost, which is a small part of a cent and kept as it was sent.
- **API-R5**: every value has limits, far beyond any real claim, so that it can be added up and stored. An amount is at most $10,000,000, a count or a number of hours 10,000, and a run id 2,147,483,647. Text and ids can't hold a NUL character. Anything else, such as infinity or `NaN`, gets 422, never a 500.

## Operations

All paths start with `/api`. There are 57 operations.

| Operation id | Method and path | Request | Success | Refusals |
| --- | --- | --- | --- | --- |
| `health` | GET `/health` | none | 200 `{"status":"ok"}` | none |
| `list_claims` | GET `/claims` | none | 200 `ClaimSummary[]` in id order, without the evaluations' copies | none |
| `list_unfinished_claims` | GET `/unfinished-claims` | none | 200 `Claim[]` in id order: in progress, or approved, not held and unpaid. No copies | none |
| `get_claim` | GET `/claims/{claim_id}` | none | 200 `Claim` | 404 |
| `get_policy` | GET `/policies/{policy_id}` | none | 200 `Policy` | 404 |
| `get_claim_history` | GET `/customers/{customer_id}/claims` | none | 200 `PreviousClaim[]`, with no contact details | 404 |
| `get_signed_in_handler` | GET `/signed-in-handler` | none | 200 `Handler`, the one whose token the request carries | See Signed-in handlers |
| `list_configurations` | GET `/configurations` | none | 200 `ConfigurationVersion[]`, newest first | none |
| `get_current_configuration` | GET `/configurations/current` | none | 200 `Configuration`, the newest version that was kept. It holds no score | none |
| `get_configuration` | GET `/configurations/{version}` | none | 200 `Configuration`, with no score | 404, 422 |
| `get_configuration_diff` | GET `/configurations/{version}/diff` | none | 200 `ConfigurationDiff`, against the version it was made from | 404 no such version, or one not made from another, 422 |
| `list_recipes` | GET `/recipes` | none | 200 `Recipe[]`, newest first | none |
| `get_recipe_diff` | GET `/recipes/{version}/diff` | none | 200 `RecipeDiff`, against the one before | 404 no such recipe, or the first one, 422 |
| `get_settings` | GET `/settings` | none | 200 `PlatformSettings` | none |
| `change_settings` | PUT `/settings` | `Settings`, every value | 200 `SettingsRecord`, now in force | 403 a handler who can't sign off over the limit, 422 |
| `list_steps` | GET `/claims/{claim_id}/steps` | none | 200 `Step[]` in order | 404 |
| `start_claim` | POST `/claims/{claim_id}/start` | `{"thread_id": str ≥1 char}` | 200 `Claim` | 404, 409 not waiting, 422 |
| `return_claim` | POST `/claims/{claim_id}/return` | none | 200 `Claim`, now `waiting` with no thread id | 404, 409 not in progress or decided, 422 |
| `record_step` | POST `/claims/{claim_id}/steps` | `{"kind": "tool_call"\|"tool_result"\|"message"\|"read", "content": str ≥1 char}` | 200 `Step` | 404, 409 not started, 422 |
| `calculate_payout` | POST `/claims/{claim_id}/payout` | `{"benefit", "lines": CoveredLine[] ≥1, "paid_by_others" ≥0}` | 200 `Payout`, and nothing changes | 404, 422 |
| `record_decision` | POST `/claims/{claim_id}/decision` | `{"decision", "payout" ≥0, "section" ≥1 char, "reason" ≥1 char}` | 200 `Claim`, also when this decision was recorded already | 404, 409 not in progress, or decided differently, 422 |
| `pay_claim` | POST `/claims/{claim_id}/payment` | `{"amount" >0}` | 200 `Claim`, also when it was paid this amount already | 404, 409 not approved, 403 held, 422 wrong amount, 409 already paid another amount |
| `sign_off_claim` | POST `/claims/{claim_id}/sign-off` | none | 200 `Claim`, now `in_progress` and signed off by the signed-in handler. The backend then tells the agent, which pays | 404, 409 a copy or not held, 403 handler not allowed |
| `fail_claim` | POST `/claims/{claim_id}/fail` | `{"reason": str ≥1 char}` | 200 `Claim`, now `waiting`, or `left_for_handler` on its second failure | 404, 409 not in progress or decided, 422 |
| `start_work` | POST `/claims/{claim_id}/work` | `{"run_id": int \| null}` | 200 `Work`, on the claim's thread | 404 claim or run, 409 not started, 422 |
| `record_model_call` | POST `/work/{work_id}/model-calls` | `{"input_tokens" ≥0, "output_tokens" ≥0, "cost" ≥0 \| null, "seconds" ≥0}` | 200 `ModelCall` | 404, 422 |
| `finish_work` | POST `/work/{work_id}/finish` | `{"seconds" ≥0}` | 200 `Work` | 404, 422 |
| `start_dispatch` | POST `/dispatches/start` | `{"agents": int 1 to 25}` | 202 with the same body. The backend writes nothing, and asks the agent's service, which creates the dispatch | 422, 409 a run is going, with the service's reason, 503 the service isn't running or doesn't answer |
| `create_dispatch` | POST `/dispatches` | `{"agents": int 1 to 25}` | 200 `Run`, `running`, on the current version. Any earlier run still running becomes `stopped` (FR-LC-12) | 422 |
| `stop_runs` | POST `/runs/stop` | none | 200 `Run[]`, the ones that were still running, now `stopped`. A round that was being worked is stopped too | none |
| `get_latest_dispatch` | GET `/dispatches/latest` | none | 200 `Dispatch`, the newest | 404 no dispatch yet |
| `record_run_claims` | POST `/runs/{run_id}/claims` | `{"claim_ids": str[]}` | 200 `Run`, with its claims kept in order. The same list again changes nothing | 404 run or claim, 409 not running, 409 already has other claims, 422 also for a claim listed twice |
| `finish_run` | POST `/runs/{run_id}/finish` | none | 200 `Run`, `finished`. For an evaluation, once the judge has graded its claims, within 15 seconds (FR-IMP-09). `stopped` if its round's spending limit cut it short | 404, 409 not running, 422 |
| `start_evaluation` | POST `/evaluations/start` | `{"agents": int 1 to 25, "claim_set": "evaluation"\|"held_out", "tiny": bool}` | 202 with the same body. The backend writes nothing, and asks the agent's service, which creates the evaluation | As `start_dispatch` |
| `create_evaluation` | POST `/evaluations` | The same as `start_evaluation` | 200 `Run`, `running`, on the current version, with `round_id`, null here, and the `claim_ids[]` of its copies, oldest submitted first. Any earlier run still running becomes `stopped` | 422 |
| `list_evaluations` | GET `/evaluations` | none | 200 `EvaluationSummary[]`, newest first | none |
| `get_evaluation` | GET `/evaluations/{run_id}` | none | 200 `Evaluation` | 404 no such evaluation, 422 |
| `start_round` | POST `/rounds/start` | none | 202 `Handler`, the one who started it. The backend writes nothing, and asks the agent's service, which creates the round | As `start_dispatch`, 403 a handler who can't sign off over the limit, 409 a round is open |
| `stop_round` | POST `/rounds/{round_id}/stop` | none | 200 `Round`, now `stopped` | 403 as above, 404, 409 already ended |
| `decide_proposal` | POST `/proposals/{proposal_id}/decide` | `{"approved": bool, "reason": str \| null}`, with a reason for a rejection only | 202 with the same body. The backend writes nothing, and asks the agent's service, which records it and carries on | 422, 403 as above, 404, 409 a run is going, already decided, or the round has ended, 503 as `start_dispatch` |
| `list_rounds` | GET `/rounds` | none | 200 `Round[]`, newest first | none |
| `get_round` | GET `/rounds/{round_id}` | none | 200 `Round` | 404 |
| `get_proposal` | GET `/proposals/{proposal_id}` | none | 200 `Proposal`, with what it changes | 404 |
| `list_version_scores` | GET `/version-scores` | none | 200 `VersionScores[]`, by version | none |
| `create_round` | POST `/rounds` | `{"handler_id", "thread_id": str ≥1 char}` | 200 `Round`, `first_evaluations` | 403 handler not allowed, 409 a round is open, 422 |
| `begin_evaluations` | POST `/rounds/{round_id}/begin-evaluations` | none | 200 `{"claim_sets": [...], "refused": str \| null}`, the evaluations to run, or why the round can't pay for them, which rolls a new version back or stops the round | 404, 409 nothing to evaluate, or the wrong stage |
| `create_round_evaluation` | POST `/rounds/{round_id}/evaluations` | `{"claim_set": "evaluation"\|"held_out"}` | 200 as `create_evaluation`, on the round's version and with its number of claim agents | 404, 409 wrong stage, 422 |
| `record_scores` | POST `/rounds/{round_id}/scores` | none | 200 `RoundScores`, with the verdict on a new version | 404, 409 wrong stage |
| `read_results` | GET `/rounds/{round_id}/results` | none | 200 `Results`, for the improver | 404, 409 the current version has no evaluation yet |
| `propose_change` | POST `/rounds/{round_id}/change-proposals` | `{"instructions", "model", "reasoning_effort", "reason": str ≥1 char}` | 200 `Proposal`, and the round waits | 404, 422 also when it isn't allowed (FR-IMP-16), 409 wrong stage |
| `propose_recipe` | POST `/rounds/{round_id}/recipe-proposals` | `{"recipe", "reason": str ≥1 char}` | 200 `Proposal`, and the round waits | As `propose_change` |
| `record_proposal_decision` | POST `/proposals/{proposal_id}/decision` | As `decide_proposal`, plus `handler_id` | 200 `Proposal`. An approval makes the new version | 403 handler not allowed, 404, 409 already decided, or the round has ended, 422 |
| `record_improver_call` | POST `/rounds/{round_id}/model-calls` | `{"input_tokens" ≥0, "output_tokens" ≥0, "cost" ≥0 \| null}` | 200 `ImproverCall`, even after a stop | 404, 422 |
| `finish_round` | POST `/rounds/{round_id}/finish` | none | 200 `Round`, `finished`. A version it never evaluated is rolled back | 404, 409 wrong stage |
| `abandon_round` | POST `/rounds/{round_id}/abandon` | `{"reason": str ≥1 char}` | 200 `Round`, `stopped` with the reason, or as it was if it has ended | 404, 422 |
| `list_sections` | GET `/sections` | none | 200 `SectionRef[]`: the wording's sections, then the manual's | none |
| `read_section` | GET `/sections/{document}/{number}` | none | 200 `Section` | 404 |

**Signed-in handlers.** `get_signed_in_handler`, `sign_off_claim`, `start_dispatch`, `start_evaluation`, `change_settings`, `start_round`, `stop_round` and `decide_proposal` need the header `Authorization: Bearer <token>`, with the access token Supabase Auth gave the dashboard. Before anything else in the last column they answer 401 without a valid token, 403 when it isn't one of our handlers', and 503 when it can't be checked (SEC-14).

Request validation (422 for a malformed body, such as a zero or negative amount) happens first. Then the refusals are checked in the order listed in the last column, which VC-17 fixes for `pay_claim`. An id that breaks API-R5 gets 422 from any operation. A request that loses a race to change the same claim gets the same answer as one that arrived after the change (FR-LC-09).

## Status codes

| Code | Meaning in this API |
| --- | --- |
| 200 | Done |
| 202 | The agent's service was asked, and works in the background |
| 401 | The action needs a signed-in handler |
| 403 | Not allowed: a payment held for sign-off, someone who isn't a handler, or a handler without the right to sign off |
| 404 | The claim, policy, customer, handler, run or section doesn't exist, or there's no run yet |
| 409 | Not allowed in the claim's or the run's current state |
| 422 | The request is malformed or breaks a rule about its values |
| 503 | The agent's service can't be asked, or a sign-in can't be checked |
| 500 | A fault in the backend. Never expected, and always a defect |

## Data shapes

These match `backend/models.py` and `dashboard/src/api.ts`, which must stay in step (VC-03).

- **ClaimSummary**: `claim_id`, `customer_name`, `claim_type`, `summary`, `amount_claimed`, `submitted_on`, `status`, `decision` (or null), `payout` (or null).
- **Claim**: everything in ClaimSummary except `decision` and `payout`, plus `policy_id`, `customer_id`, `incident_date`, `incident_location`, `story`, `items[]` (`description`, `category`, `amount`), `documents[]` (`name`, `type`, `content`), `run_id` (the evaluation a copy belongs to, or null), `thread_id` (or null), `failures` (how many times it has failed), `failure` (the last reason, or null), `decision` (a Decision, or null), `sign_off` (a SignOff, or null) and `payment` (or null).
- **Decision**: `decision`, `payout`, `section`, `reason`, `decided_at`.
- **SignOff**: `signed_off_by` (the handler's name), `signed_off_at`.
- **Payment**: `amount`, `paid_at`, and `signed_off_by` and `signed_off_at` from the sign-off, both null for a payout within the limit.
- **CoveredLine**: `description`, `amount` ≥0, `quantity` ≥1, `kind` (`item`, `electronics`, `cash`, `expense`, `hotel` or `meals_without_receipts`), `nights` ≥0, and above 0 for a hotel, `hours` ≥0, and above 0 for `meals_without_receipts`. Every field is required.
- **Payout**: `calculation[]` (`step`, `amount`), `payout`, `needs_sign_off`.
- **Configuration**: `version`, `instructions`, `model`, `reasoning_effort` (`default` when the model isn't told).
- **ConfigurationVersion**: everything in Configuration, plus `reason`, `based_on` (or null), `round_id` (or null), `approved_by` and `approved_at` (null for the first version), `kept` (null until our rule decides) and `current`.
- **Recipe**: `version`, `recipe`, `reason`, `round_id` (or null), `approved_by` and `approved_at` (or null).
- **RecipeDiff**: `based_on`, `lines[]` (DiffLine: `kind`, which is `same`, `added`, `removed` or `gap`, `text`, `old_line` and `new_line`, each null where it doesn't apply). No lines means the text is the same.
- **ConfigurationDiff**: everything in RecipeDiff, plus `model_before`, `model_after`, `reasoning_effort_before` and `reasoning_effort_after`.
- **Settings**: `payout_approval_limit`, `objectives` (`accuracy`, `grade`), `noise` and `tolerance` (each `accuracy`, `grade`, `cost_per_claim`, `seconds_per_claim`), `spending_limit`, `agents`. Accuracy is a share from 0 to 1, a grade from 0 to 3, and the parts of the cost and the time from 0 to 10.
- **SettingsRecord**: everything in Settings, plus `settings_id`, `changed_by` and `changed_at` (null for the first).
- **PlatformSettings**: `current` (SettingsRecord), `earlier[]` (SettingsRecord, newest first) and `models[]` (AllowedModel: `model`, `reasoning_efforts[]`, `input_price`, `output_price`, in dollars per million tokens).
- **Policy**: `policy_id`, `customer_id`, `plan`, `add_ons[]`, `purchased_on`, `sold_through`, `trip` (`destination`, `departs_on`, `returns_on`, `trip_cost`), `travelers[]`, `status`.
- **PreviousClaim**: `claim_id`, `filed_on`, `incident_date`, `claim_type`, `summary`, `outcome`, `amount_paid`.
- **Handler**: `handler_id`, `name`, `role`, `can_approve_over_limit`. The email address that finds them when they sign in is stored and never served.
- **Step**: `step_id` (rising), `thread_id`, `kind`, `content`, `created_at`.
- **Work**: `work_id`, `claim_id`, `run_id` (or null), `thread_id`, `started_at`, `seconds` (or null until it's finished).
- **ModelCall**: `call_id`, `work_id`, `input_tokens`, `output_tokens`, `cost` (or null), `seconds`, the time its piece of work had taken by then.
- **Run**: `run_id`, `agents` (N), `version` (of the claim agent's configuration), `model`, `reasoning_effort` (`default` when the model isn't told), `status` (`running`, `finished` or `stopped`), `started_at`, `finished_at` (or null), `seconds` (or null until it's finished).
- **Dispatch**: everything in Run, plus `claims[]` (RunClaim, in the order they were taken), `cost` (or null when no cost was reported) and `summary` (RunSummary).
- **RunClaim**: `claim_id`, `customer_name`, `status`, `decision` (or null), `payout` (or null), `failures`, and the `cost`, `tokens` and `seconds` of the work on it in this run, every try included, or null.
- **EvaluationSummary**: everything in Run, plus `round_id` (the round that asked for it, or null), `claim_set` (`evaluation` or `held_out`), `tiny`, `cost` (the claim agents', or null), `judge_cost` (or null) and `measures` (Measures, or null unless it's finished).
- **Measures**: `decision_accuracy`, `accuracy` and `straight_through`, which are shares from 0 to 1, `mistake_cost` in dollars, `grade` from 0 to 3, or null when nothing was graded, and `cost_per_claim` and `seconds_per_claim`, each null when nothing was reported (FR-EVAL-10).
- **Evaluation**: everything in EvaluationSummary, plus `claims[]` (EvaluationClaim, in the order they were taken).
- **EvaluationClaim**: everything in RunClaim, plus `source_id` (the claim it was copied from), `reason` (the agent's, or null), `handler_decision`, `handler_payout`, `decision_right`, `right` (the decision and the payout), `mistake_cost` and `grade` (Grade, or null when it wasn't graded).
- **Grade**: `score` from 0 to 3, `letter` (`F`, `C`, `B` or `A`), and `same_grounds` and `same_section`, each from 0 to 1, how likely it is to be true.
- **Scores**: `accuracy`, `grade`, `cost_per_claim` and `seconds_per_claim`, averages, each null when nothing was reported.
- **VersionScores**: `version`, `evaluation` and `held_out` (Scores, or null where no round has run one).
- **Round**: `round_id`, `thread_id`, `stage` (`specs/improvement.md`), `settings` (SettingsRecord), `recipe_version`, `started_from`, `planned` (how many evaluations its stage runs), `evaluations[]` (`run_id`, `version`, `claim_set`, `status`), `proposals[]` (ProposalSummary), `version` it tried and `new_recipe` (or null), `before` and `after` (Scores on the held-out set, or null), `kept` and `why` (or null), `cost` (`improver`, `evaluations`, `judge`, `total`), `started_by`, `started_at`, `stopped_by`, `ended_at` and `ended_why` (or null).
- **ProposalSummary**: `proposal_id`, `round_id`, `kind` (`change` or `recipe`), `reason`, `proposed_at`, `approved` (null until a handler decides), `decided_by`, `decided_at` and `rejection` (or null).
- **Proposal**: everything in ProposalSummary, plus `change` (ConfigurationDiff) or `recipe` (RecipeDiff), the other null.
- **RoundScores**: `kept` and `why` (or null), `current_version`, `held_out_before`, `held_out_after` and `evaluation_after` (Scores, or null).
- **Results**: `current_version`, `instructions`, `model`, `reasoning_effort`, `scores` (`evaluation`, `held_out`), `evaluation_set` (`wrong[]` and `explained_least_well[]`, each a claim's id and summary with the agent's answer, the handler's and the judge's grade), `earlier_rounds[]`, `objectives_on_the_held_out_set`, `noise`, `tolerance`, `rule`, `budget_left` and `models_allowed[]`.
- **RunSummary**: `approved`, `declined` and `referred`, which are counts, `waiting_for_sign_off[]` (`claim_id`, `payout`), and the claim ids `left_for_handler[]`, `in_progress[]` and `waiting[]`.
- **SectionRef**: `document` (`wording` or `manual`), `number`, `title`.
- **Section**: everything in SectionRef, plus `text`, the section without its heading.

## Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-11 | A claim, policy or customer id that doesn't exist | 404 with the id in the message, in the API and on screen |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-03 | Data shapes | Backend models and dashboard types have the same fields | `test_the_dashboards_types_match_the_backends_models` |
| VC-61 | Operations | Dispatches: create, the latest with its claims in order, its cost, its time and its summary from the records, finish, and their refusals. Sections: the 12 of the wording and the 14 of the manual, one at a time | `test_create_a_dispatch`, `test_no_dispatch_yet`, `test_a_dispatch_has_from_1_to_25_agents`, `test_a_dispatch_shows_its_claims_in_order`, `test_the_summary_comes_from_the_records`, `test_each_run_has_its_own_cost_and_time`, `test_killed_work_has_its_time_up_to_its_last_call`, `test_a_run_takes_claims_only_while_it_runs`, `test_finish_run`, `test_a_run_removed_by_a_reseed_is_not_found`, `test_list_sections`, `test_read_section` |
| VC-85 | Operations | Starting a dispatch asks the service with N and writes nothing. A 409 passes on the service's reason, and a service that's down, slow or broken gives a 503. `stop_runs` marks only what's still running | `test_starting_a_dispatch_asks_the_service_and_writes_nothing`, `test_a_second_start_is_refused_with_the_services_reason`, `test_a_start_says_when_the_service_cant_be_asked`, `test_a_service_that_breaks_is_not_an_error_in_the_backend`, `test_a_start_needs_from_1_to_25_agents`, `test_stop_runs_marks_what_is_still_running` |
| VC-90 | Operations | Starting an evaluation asks the service with the set, `tiny` and N, and writes nothing. An unknown set, or an N outside 1 to 25, is refused | `test_starting_an_evaluation_asks_the_service_and_writes_nothing`, `test_a_start_needs_a_known_set_and_from_1_to_25_agents` |
| VC-96 | FR-AGT-08 | A run's claims are recorded once. The same list again changes nothing, another list gets 409, and a claim listed twice 422. A second request at the same moment waits for the first, then gets the same answers. A claim that isn't known is refused before any of these | `test_a_runs_claims_are_recorded_once`, `test_a_runs_claims_recorded_twice_at_once`, `test_an_unknown_claim_is_refused_first` |
| VC-80 | Operations | Work on a claim is recorded on its thread, with its run or with none, and refused for a claim that isn't started and for ids that don't exist | `test_work_on_a_claim_is_recorded_on_its_thread`, `test_work_is_recorded_with_its_run`, `test_work_needs_a_started_claim_and_a_known_run`, `test_a_cost_or_a_time_that_makes_no_sense_is_refused` |
| VC-04 | API-R1 | Every operation has an id, a one-line docstring and only required inputs | `test_every_operation_follows_the_api_rules` |
| VC-77 | API-R3, API-R5, SEC-10 | A value out of range gets 422 and changes nothing, in a body or a path. December 26, 2026: these tests passed on Postgres too, for the operations of that day | `test_a_value_out_of_range_is_refused`, `test_an_id_with_a_nul_character_is_refused` |
