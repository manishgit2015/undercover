# Evaluations and scoring against the handlers' decisions

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the evaluations, which work copies of our labelled claims, and how the agent's decisions are scored against the handlers'.

## Requirements (FR-EVAL)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-EVAL-01 | `uv run -m scoring` must compare each recorded decision on the queue with the handler's decision for the same claim, on the decision kind and on the payout | The report lists each claim with both results, then the totals |
| FR-EVAL-02 | The labels must stay apart from everything the agent and the handlers' claim pages see. Only `backend/evaluations.py` reads `data/evals/`, as the store is seeded, and queries what it kept: the held-out claims, and for each labelled claim the handler's decision, their payout, reason and reference, its set and whether it's `tiny`. The reason and the reference go only to the judge (FR-IMP-07). Only `list_evaluations` and `get_evaluation` return the handlers' decisions or anything worked out from them. The scoring command reads `data/evals/decisions.json` in its own package, and gets the recorded decisions through the backend's API | VC-53, VC-54, VC-89 and VC-95 |
| FR-EVAL-03 | The scoring command must count a payout as right when it's within $0.01 of the handler's payout. An evaluation allows $1 (FR-EVAL-10) | VC-30 |
| FR-EVAL-04 | Scores must be reported separately for routine, hard and manual claims, as tagged in the evaluation data. The headline counts every claim, manual ones included, against NFR-QUAL-01 (Q-02). A claim with no decision, such as one left for a handler, is scored undecided and wrong. The command exits 1 when a target is missed | The report has a line per difficulty, and a headline over every claim |
| FR-EVAL-05 | The held-out claims must only be scored after a change to the instructions is finished, never used while writing it (`data/README.md`) | Process control, recorded in the change's plan |
| FR-EVAL-07 | The report must also count the reasons of two or three sentences and the sections that name a section of the wording (Q-08, Q-09) | VC-31 |
| FR-EVAL-08 | An evaluation must be a run of the same dispatcher and claim agents on copies of one labelled set: the `evaluation` set, whose 25 claims are the queue's, or the `held_out` set of 25 more. `tiny` works only the set's five tiny claims. N, from 1 to 25, is chosen as for a dispatch. The backend makes the copies and records them with the run, and the agent's service works them. An evaluation is a run, so only one goes at a time (FR-AGT-29) | VC-87, VC-88 |
| FR-EVAL-09 | An evaluation must never touch the queue. Each copy is a new claim, named after its original and the evaluation, such as `CLM-1001-8`, with that id in its record too. Copies aren't in the queue, its counts or the unfinished claims, so no dispatch works one, and the command refuses one. Nobody signs off a copy: one held over the limit ends there, unpaid. When a copy ends, however it ends, its saved progress is cleared | VC-87, VC-88 |
| FR-EVAL-10 | A finished evaluation must have these measures over every one of its claims, a claim with no decision counting as a referral: `decision_accuracy`, the share whose decision matches the handler's. `accuracy`, the share whose payout is within $1 as well. `mistake_cost`, the sum of the difference on an approval both made, $1,500 for each wrongful decline, the payout of each wrongful approval, and $50 for each needless referral. `straight_through`, the share the agent didn't refer. `grade`, the average of the judge's scores (FR-IMP-07). `cost_per_claim` and `seconds_per_claim`, averages of the agent's work on a claim, every try included. They leave out a claim with nothing recorded, such as one that was never reached, and a model call whose cost wasn't reported adds nothing. The run also has its total cost and time, and the judge's cost | VC-87, VC-103 |
| FR-EVAL-11 | An evaluation that stopped must keep its claims and show no measures, because every claim it never reached would count as a referral | VC-87 |
| FR-EVAL-12 | The evaluations must be kept, newest first, until a reseed, each with its set, `tiny`, N, version of the configuration, model, reasoning effort, status and measures | VC-87 |

FR-EVAL-06 described a separate store for the held-out claims. Change `manish-swarm` replaced it with evaluations, and its number isn't used again.

## Workflows

**W-06: Score the queue.** After a dispatch, the operator runs `uv run -m scoring`, which takes no arguments, and reads the accuracy by decision and by payout, by difficulty and against the targets.

**W-10: Evaluate the agent.** On the scoreboard, a handler starts an evaluation with a set, all of it or its tiny five, and N (W-11). The backend asks the agent's service, which creates the evaluation with its copies and works them. The scoreboard then lists it with its measures. It gives what the command can't, the held-out set and the cost of mistakes. The command gives what it doesn't: the results by difficulty, the length of the reasons, and our accepted targets, with payouts right to the cent.

## Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-16 | A claim that needs the claims manual (tagged `manual` in the evaluation data) | The agent looks up the manual's sections it needs. Its result counts toward the headline, and is also reported with the other manual claims (FR-EVAL-04, Q-02) |
| EC-31 | A copy keeps hitting rate limits until its tries run out (FR-AGT-31) | It's left in progress with no decision, counts as a referral, and the evaluation finishes. Its saved progress is cleared, because no dispatch carries it on |
| EC-32 | A reseed while an evaluation or a dispatch is working | The run and its claims are gone, so its requests get 404 or 409, never 500, and the service logs that the run failed. The new records are untouched |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-30 | NFR-QUAL-01, FR-EVAL-01, -03, -04 | Scoring by decision and payout, by difficulty, against the targets, with manual claims counted and a claim left for a handler scored undecided | `scoring/tests/test_score.py`, including `test_manual_claims_count_toward_the_targets` and `test_decisions_come_from_the_backend`, and the scoring run |
| VC-31 | FR-AGT-06, FR-EVAL-07 | Each reason is two or three sentences and names a section of the wording | `test_sentences`, `test_names_a_section`, `test_the_wording_has_twelve_sections`, and the scoring run |
| VC-87 | FR-EVAL-08 to FR-EVAL-12, FR-LC-13 | Each measure matches one worked out by hand, on made-up decisions: every kind of mistake, a payout $1.00 and $1.01 off, a held approval and undecided claims. A stopped evaluation has no measures. The queue stays as it was, copies have their own ids, `tiny` is five claims of either set, held-out claims are never in the queue, a copy's sign-off is refused, costs and times stay apart, and a reseed empties the list | `test_the_measures_match_ones_worked_out_by_hand`, `test_a_stopped_evaluation_has_its_claims_and_no_measures`, `test_an_evaluation_leaves_the_queue_as_it_was`, `test_a_copy_has_its_own_id_in_its_record_and_its_page`, `test_copies_are_worked_oldest_submitted_first`, `test_tiny_is_five_claims_of_either_set`, `test_the_held_out_claims_are_never_in_the_queue`, `test_nobody_signs_off_a_copy_and_a_held_one_cant_be_paid`, `test_runs_keep_their_costs_and_times_apart`, `test_the_scoreboard_lists_what_each_evaluation_was`, `test_an_evaluation_with_no_reported_cost_has_none`, `test_only_an_evaluation_is_found_on_the_scoreboard`, `test_a_reseed_empties_the_scoreboard` |
| VC-88 | FR-EVAL-08, FR-EVAL-09, EC-31, EC-32 | The dispatcher and the claim agent work an evaluation with a stub model and leave the queue alone, and the next dispatch works no copy. No copy's progress is left, held, failed, busy or decided, while a dispatch's held claim keeps its own. The command refuses a copy, and the service starts an evaluation | `test_an_evaluation_works_its_copies_and_leaves_the_queue`, `test_a_copys_progress_is_gone_when_it_ends`, `test_a_dispatchs_held_claim_keeps_its_progress`, `test_a_copy_that_stays_busy_counts_as_a_referral`, `test_a_rate_limit_carries_a_copy_on_as_the_same_attempt`, `test_an_evaluation_ends_when_a_copys_progress_cant_be_cleared`, `test_the_command_doesnt_work_a_copy`, `test_a_reseed_during_an_evaluation_gives_no_500`, `test_the_service_starts_an_evaluation` |
