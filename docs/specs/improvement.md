# The agent's configuration and its improvement

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the versions of the claim agent's configuration, the recipe the improver follows, the platform's settings and the models the claim agent may use. The judge, the improver and its rounds are being built in change `manish-improve`, and join this file as they are.

## Requirements

| ID | Requirement | Verification |
| --- | --- | --- |
| FR-IMP-01 | The claim agent's instructions, model and reasoning effort must be one configuration, kept in versions that never change once they're made. A version records its reason, the version it was made from, the round that proposed it, who approved it and when, and whether it was kept. Seeding makes version 1 from `backend/instructions/claim.md`, with `openai/gpt-6-luna` at `low`. A model that isn't told how hard to think has the effort `default`. Luna's `none` is a level of its own | VC-99 |
| FR-IMP-02 | The current version must be the newest one that was kept. A dispatch, and an evaluation started on the scoreboard, must use it, record it, and work every claim with that version's instructions, model and reasoning effort, even if another version becomes current meanwhile | VC-20, VC-99 |
| FR-IMP-03 | A version's changes must be shown against the version it was made from, which isn't always the number before it: the lines added and removed, three unchanged lines around each change, and the model and the reasoning effort before and after. A recipe is compared with the one before it | VC-99 |
| FR-IMP-04 | The recipe the improver follows must be kept in versions too. Seeding makes version 1 from `backend/instructions/recipe.md` | VC-99 |
| FR-IMP-05 | The platform's settings must be kept by the backend: the approval limit, the objectives for accuracy and the grade, the noise and the tolerance for accuracy, the grade, cost per claim and time per claim, the spending limit for a round, and how many claim agents work at once in a round. They start from `company.json` and `improvement.json` in `data/`. A change is a new record with the handler and the time, and the newest is in force. A value out of range must be refused | VC-100 |
| FR-IMP-06 | The models the claim agent may use, with their reasoning efforts and their prices in dollars per million tokens, must come from `data/models.json`, and no operation may change them. With `MODEL_NAME` set, that model must take the place of every version's and be the only one allowed, at the effort `default` and a price of 0 | VC-99 |

## The settings at the start

| | Accuracy | Grade | Cost per claim | Time per claim |
| --- | --- | --- | --- | --- |
| Objective (at least) | 60% | 1.0 of 3 | | |
| Noise | 10 points | 0.15 | 15% | 15% |
| Tolerance | 10 points | 0.15 | 100% | 25% |

The noise is how far a measure must improve to count, and the tolerance how far it may get worse. Accuracy and the grade are compared as differences, and cost and time as parts of the old value. The approval limit is $1,000, the spending limit $0.50 for a round, and 25 claim agents work at once.

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-99 | FR-IMP-01 to FR-IMP-04, FR-IMP-06 | The first versions, the current one among kept, rolled back and undecided ones, a run's record of its version, `MODEL_NAME`, and the diffs | `test_the_first_version_is_the_claim_agent_as_it_was`, `test_the_current_version_is_the_newest_one_kept`, `test_a_run_records_the_version_in_use`, `test_a_runs_claim_agents_are_built_from_its_version`, `test_model_name_replaces_every_versions_model`, `test_a_diff_is_against_the_version_it_was_made_from`, `test_a_recipes_diff_is_against_the_one_before`, `test_a_diff_shows_each_change_with_a_few_lines_around_it`, `test_the_same_text_has_no_diff`, `test_a_version_or_a_diff_that_isnt_there` |
| VC-100 | FR-IMP-05, FR-DATA-04, SEC-15 | The first settings, a change with who made it and when, a new approval limit that applies to the next decision and leaves a held claim held, and a change refused for Marcus Oyelaran or for a value out of range | `test_the_settings_start_as_our_teams_lab_had_them`, `test_a_change_records_who_made_it_and_when`, `test_a_new_approval_limit_applies_to_the_next_decision`, `test_marcus_cant_change_a_setting`, `test_a_setting_out_of_range_is_refused` |
