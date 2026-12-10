# Scoring against the handlers' decisions

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers how the agent's decisions are scored against the handlers', and the held-out store.

## Requirements (FR-EVAL)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-EVAL-01 | `uv run -m scoring` must compare each recorded decision with the handler's decision for the same claim, on the decision kind and on the payout | The report lists each claim with both results, then the totals |
| FR-EVAL-02 | Scoring must read `data/evals/` outside the agent and the backend, in its own package, `scoring/`, and get the recorded decisions through the backend's API. Nothing from `data/evals/` may reach the agent's context, the backend's store or the API | VC-53 and VC-54 |
| FR-EVAL-03 | A payout counts as right when it's within $0.01 of the handler's payout | VC-30 |
| FR-EVAL-04 | Scores must be reported separately for routine, hard and manual claims, as tagged in the evaluation data. The headline counts every claim, manual ones included, against NFR-QUAL-01 (Q-02). A claim with no decision, such as one left for a handler, is scored undecided and wrong. The command exits 1 when a target is missed | The report has a line per difficulty, and a headline over every claim |
| FR-EVAL-05 | The held-out claims must only be scored after a change to the instructions is finished, never used while writing it (`data/README.md`) | Process control, recorded in the change's plan |
| FR-EVAL-06 | `uv run -m scoring build-held-out` must build a separate store, `scoring/held_out.db`, with the held-out claims waiting in place of the queue and none of their decisions. `uv run -m scoring --held-out` scores a run on it. **[OPEN] Q-17**: serving that store to the agent waits for the clarification of SEC-03 | VC-32. The store holds only the held-out claims |
| FR-EVAL-07 | The report must also count the reasons of two or three sentences and the sections that name a section of the wording (Q-08, Q-09) | VC-31 |

## Workflows

**W-06: Score the agent.** After a queue run, the operator runs `uv run -m scoring` and reads the accuracy by decision and by payout, by difficulty and against the targets.

## Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-16 | A claim that needs the claims manual (tagged `manual` in the evaluation data) | The agent looks up the manual's sections it needs. Its result counts toward the headline, and is also reported with the other manual claims (FR-EVAL-04, Q-02) |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-30 | NFR-QUAL-01, FR-EVAL-01, -03, -04 | Scoring by decision and payout, by difficulty, against the targets, with manual claims counted and a claim left for a handler scored undecided | `scoring/tests/test_score.py`, including `test_manual_claims_count_toward_the_targets` and `test_decisions_come_from_the_backend`, and the scoring run |
| VC-31 | FR-AGT-06, FR-EVAL-07 | Each reason is two or three sentences and names a section of the wording | `test_sentences`, `test_names_a_section`, `test_the_wording_has_twelve_sections`, and the scoring run |
| VC-32 | FR-EVAL-06 | The held-out store holds only the held-out claims, and none of their decisions | `test_the_held_out_store_holds_only_the_held_out_claims`, `test_the_command_builds_the_held_out_store` |
