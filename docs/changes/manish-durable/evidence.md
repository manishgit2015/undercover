# Evidence for the review

What section 6 of `docs/REVIEW.md` asks for, beyond `plan.md`, `docs/STATUS.md` and `live-run.md`.

## Requirements and their tests

The tests behind each verification case (VC) are named in the area files in `docs/specs/`.

| Intent | Requirements | Proved by |
| --- | --- | --- |
| 1. The payout rules in our systems | FR-PAY-07, FR-AGT-24, FR-DATA-06 | VC-63, VC-64 |
| 2. Tracing in Langfuse | OBS-07, OPS-04 | VC-65, VC-76, and the traces of the live run |
| 3. Our records on Supabase | FR-DATA-02, FR-DATA-07 | VC-66, VC-67, VC-68, and two seeds of Supabase, the second with the app running |
| 4. A sign-off picks the claim back up | FR-PAY-05, FR-PAY-08, FR-AGT-28, FR-UI-04 | VC-18, VC-45, VC-74, VC-75, and three timed sign-offs on Supabase |
| 5. Work survives a restart | FR-AGT-25 to FR-AGT-27, FR-LC-12 | VC-62, VC-69 to VC-71, and a run killed and carried on, on Supabase |
| 6. Nothing happens twice | FR-LC-04, FR-LC-09, FR-PAY-06 | VC-14, VC-19, VC-72 |
| No payout over the limit without a sign-off | SEC-01, SEC-02 | VC-50, VC-51, VC-74, `test_every_move_not_allowed_is_refused` |
| The agent keeps out of our records | SEC-13 | VC-73 |
| The checks need no Supabase, Langfuse or OpenRouter | Plan decision D-04 | `npm run check` with `.env` moved away, on December 25, 2026 |
| The review's findings | API-R5, SEC-10, FR-AGT-15, FR-AGT-29, FR-PAY-07 | VC-12, VC-19, VC-25, VC-63, VC-77, VC-78 |

The checks on Supabase were done by hand, and their results are in `docs/STATUS.md` and, for the two seeds, in phase 3 of `plan.md`. FR-AGT-06 isn't met: 10 of 25 reasons had two or three sentences.

## The API, compared with `manish-main`

From the OpenAPI schema of commit 2b66177 and of this branch. No operation or field was removed.

| Operation or shape | Change |
| --- | --- |
| `calculate_payout`, `list_unfinished_claims` | Added, with the shapes `PayoutRequest`, `CoveredLine`, `Payout` and `PayoutStep` |
| `pay_claim` | Returns the `Claim`, where it returned the `Payment` |
| `Claim` | Gains `sign_off`, a new shape, `SignOff` |
| `Payment` | Gains `signed_off_at` |
| `record_decision`, `pay_claim` | The amount is at most 10,000,000 |
| `start_run` | The cap is at most 10,000 |
| `write_todos`, `finish_run` | The run id is from 1 to 2,147,483,647 |
| `sign_off_claim` | The handler id needs at least 1 character |
| `sign_off_claim`, `start_run` | New descriptions, because a sign-off no longer pays and a new run no longer fails claims |

The schema doesn't show four more changes: the same decision or payment sent again gets a 200 with the claim, where it got a 409, text and ids can't hold a NUL character, infinity and `NaN` are refused, and a 422 no longer repeats the value it refuses.
