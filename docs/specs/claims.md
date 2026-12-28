# Claims: lifecycle, payment and sign-off

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the claim's states and the backend's rules for deciding, paying, signing off, failing and returning a claim.

## Claim lifecycle (FR-LC)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-LC-01 | A claim must be in exactly one of five states: `waiting`, `in_progress`, `waiting_for_sign_off`, `decided` or `left_for_handler` | The API never returns any other value |
| FR-LC-02 | The only allowed moves are the ones in Claim states below. Any other request must be refused with 409 and leave the claim unchanged | VC-10 tries every disallowed move |
| FR-LC-03 | Starting a claim must need a non-empty thread id, must work only on a `waiting` claim, and must record the thread id | A second start gets 409 |
| FR-LC-04 | A claim must get exactly one decision, recorded only while it is `in_progress`. Recording the same decision again, with the same kind, payout, section and reason, must change nothing and return the claim | A different second decision gets 409, and the first one stands |
| FR-LC-05 | A decision must carry the kind (approve, decline or refer), the payout in US dollars rounded to cents, the section relied on, the reason and the time. Once rounded, an approval must pay more than zero, and a decline or referral must pay exactly zero | Breaking any of these gets 422, and so does an approval of less than half a cent, and records nothing |
| FR-LC-06 | An approval whose payout is over the limit must move the claim to `waiting_for_sign_off`. Every other decision must move it to `decided` | $1,000.00 moves to `decided` and $1,000.01 is held, under the limit the platform starts with |
| FR-LC-07 | A referral must count as decided. **[OPEN] Q-06**: no handler workflow for a referred claim is defined | A referral shows as "Decided" with the decision "Refer" |
| FR-LC-08 | An operator must be able to return a claim stuck `in_progress` to `waiting` with `return_claim`, without reseeding. The claim keeps its steps, and its thread id is cleared, so a late step from the old run is refused | Only an `in_progress` claim with no decision returns. Every other claim gets 409 (VC-28) |
| FR-LC-10 | A claim in progress that fails must be failed with `fail_claim`, which takes the reason. The claim's failure count rises by one, the reason is kept as its last failure, its steps are kept, and its thread id is cleared, so a late step from the failed attempt is refused. It goes back to `waiting`, or to `left_for_handler` on its second failure. Only an `in_progress` claim with no decision can fail, so a decided claim is never worked again | VC-29 |
| FR-LC-11 | A claim `left_for_handler` must refuse every operation that changes it, and stays left until a reseed. A handler deals with it outside the product. There's no way yet to send it back to the queue | VC-10 |
| FR-LC-12 | Creating a dispatch or an evaluation must mark any earlier run still running as `stopped`, and leave its claims as they are. `list_unfinished_claims` lists the queue's claims whose work was stopped: those in progress, and approvals that need no sign-off and aren't paid | VC-62 |
| FR-LC-13 | An evaluation's copy must follow the same rules as any claim, except that `sign_off_claim` refuses it with 409. `list_claims` and `list_unfinished_claims` must leave copies out, and `get_claim` shows which run one belongs to in `run_id` (FR-EVAL-09) | VC-87 |
| FR-LC-09 | Each state change must be a single conditional update of the claim's state. When two requests change the same claim at once, exactly one change happens. The other gets 409, or the claim as it stands when it asked for the same thing (FR-LC-04, FR-PAY-06), never a 500 or a second change. The update checks everything the change depends on: a payment needs an approval of that amount that isn't held, whatever an earlier read showed | VC-19 forces each interleaving |

## Payment and sign-off (FR-PAY)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-PAY-01 | Paying must be its own operation, which takes the amount | `pay_claim` is separate from `record_decision` |
| FR-PAY-02 | A payment must be refused (409) unless the claim's decision is approve | Paying a decline, a referral or an undecided claim gets 409 |
| FR-PAY-03 | While a claim is `waiting_for_sign_off`, every payment request must be refused with 403, whoever sends it and whatever the amount | VC-15 and VC-50 |
| FR-PAY-04 | The amount paid must equal the approved payout to the cent. Any other amount must be refused with 422 | Paying $0.01 more or less than the payout gets 422 |
| FR-PAY-05 | A sign-off must work only on a claim `waiting_for_sign_off`, and only by a signed-in handler whose record allows approving over the limit (SEC-14). It must record the handler's id and when, move the claim to `in_progress`, and tell the agent (FR-AGT-28). It doesn't pay. The payment that follows decides the claim, and shows the handler and the time of the sign-off | Sign-off without a valid sign-in gets 401, and by a handler without the right 403. On success the claim is `in_progress` with its sign-off and no payment |
| FR-PAY-08 | A sign-off must stand when the agent can't be reached. The claim stays `in_progress` and signed off, and is paid when the agent's service next starts, or by the next dispatch | VC-75 |
| FR-PAY-07 | `calculate_payout` must work out a payout with UnderCover's rules: each line up to its own limit, less what others have paid, less the deductible where it applies, up to the benefit's maximum, and never below zero. A line with several items counts them at the same price each, because it has one amount, so items with prices of their own need a line each. The agent isn't told this. The engineer accepted that for now, on December 26, 2026 (decision D-22). A hotel line needs its nights, and meals without receipts need the delay's hours, or it's refused. It returns each step, the payout, and whether that payout needs a sign-off. It uses the claim's own policy and changes nothing. The decision isn't held to it (Q-07) | VC-63 |
| FR-PAY-06 | A claim must be paid at most once. Paying the same amount again must change nothing and return the claim. Payments are only recorded: no money moves (OOS-03) | The store holds at most one payment per claim, and a second payment of another amount gets 409 |

## Claim states

| From | Event | To | Who triggers it |
| --- | --- | --- | --- |
| (seed) | Seed or reseed | `waiting` | Operator |
| `waiting` | `start_claim` | `in_progress` | Agent |
| `in_progress` | `record_decision`: decline, refer, or approve at or under the limit | `decided` | Agent |
| `in_progress` | `record_decision`: approve over the limit | `waiting_for_sign_off` | Agent |
| `in_progress` | `return_claim` | `waiting`, keeping its steps | Operator |
| `in_progress` | `fail_claim`, on a first failure | `waiting`, keeping its steps, with one failure | Agent's harness |
| `in_progress` | `fail_claim`, on a second failure | `left_for_handler`, keeping its steps | Agent's harness |
| `waiting_for_sign_off` | `sign_off_claim` by an allowed handler | `in_progress`, signed off | Handler |
| `in_progress`, signed off | `pay_claim` with the approved payout | `decided` (and paid) | Agent |
| `decided` (approved, unpaid) | `pay_claim` with the payout | `decided` (and paid) | Agent |

No other move exists. A `decided` claim stays decided, and a `left_for_handler` claim stays left, until a reseed.

## Workflows

**W-07: Return a stuck claim.** A claim is left in progress by a dispatch that stopped partway. The next dispatch carries on with it (FR-AGT-26), so usually nothing needs doing. To carry on with it sooner, the operator runs `uv run -m agent` on the claim. To start it afresh instead, they first call `return_claim`, as the runbook in `STATUS.md` shows. A claim left for a handler is dealt with outside the product.

## Edge cases

| ID | Case | Required behavior |
| --- | --- | --- |
| EC-01 | Approval of exactly $1,000.00 | Not held. "Over $1,000" means strictly greater (ADR-04, Q-03) |
| EC-02 | An approval over the limit is recorded, and any client then calls `pay_claim` | 403 with the reason, and the claim stays held (FR-PAY-03) |
| EC-03 | A client calls `pay_claim` with an amount different from the payout | 422, nothing paid |
| EC-04 | `pay_claim` is called twice | The second call returns the claim and changes nothing, or gets 409 for another amount |
| EC-05 | The agent calls `record_decision` twice | The first decision stands. The same decision again returns the claim, and any other gets 409 |
| EC-07 | The agent approves with a payout above the amount claimed or above the plan's maximum | **[GAP]** Recorded as is. The system doesn't check it (Q-07). Only the $1,000 hold and scoring catch it |
| EC-08 | The agent cites a section that doesn't exist in the wording | Recorded as is, and reported by scoring (FR-EVAL-07). **[OPEN] Q-08**: whether to refuse it |
| EC-09 | Two requests change the same claim at once: two starts, decisions, payments, sign-offs or failures | Exactly one change happens (FR-LC-09) |
| EC-10 | Someone signs off a claim that isn't held | 409 |
| EC-19 | A claim fails for the first time | It goes back to `waiting` with one failure and the reason, and can be started again (FR-LC-10) |
| EC-20 | A claim fails for the second time | It's left for a handler, and every change to it is refused (FR-LC-10, FR-LC-11) |
| EC-35 | Two runs are created at the same moment | Only one run goes at a time on a machine (FR-AGT-29), so the product never does this. If other clients did, each run would have its own claims. On Supabase both could show as running until the next run, or the service's next start, marks them as stopped |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-10 | FR-LC-02 | Every disallowed move gets 409 and changes nothing | `test_every_move_not_allowed_is_refused` |
| VC-11 | FR-LC-03 | Start needs a thread id and a waiting claim | `test_start_claim`, `test_start_needs_a_thread_id` |
| VC-12 | FR-LC-05 | Invalid decisions get 422 | `test_invalid_decisions`, `test_a_value_out_of_range_is_refused` |
| VC-13 | FR-LC-06, EC-01 | $1,000.00 decided, $1,000.01 held | `test_exactly_the_limit_needs_no_sign_off`, `test_a_cent_over_the_limit_waits_for_sign_off`, `test_over_the_limit_waits_for_sign_off` |
| VC-14 | FR-PAY-02, FR-PAY-06 | Pay needs an approval, and a repeat changes nothing | `test_pay_needs_an_approval`, `test_a_repeated_payment_changes_nothing`, `test_a_repeat_changes_nothing`, `test_every_move_not_allowed_is_refused` |
| VC-15 | FR-PAY-03 | A held claim refuses every payment with 403 | `test_a_held_payout_refuses_every_amount` |
| VC-16 | FR-PAY-04 | A wrong amount gets 422 | `test_payment_must_match_the_payout`, `test_a_payment_must_be_above_zero` |
| VC-17 | `specs/api.md`, Operations | The refusal order for `pay_claim` | `test_payment_refusals_come_in_order` |
| VC-18 | FR-PAY-05 | A sign-off records the handler and the time, and pays nothing. The payment then decides the claim, and shows both | `test_sign_off`, `test_a_signed_off_claim_is_paid_with_the_time_of_its_sign_off`, `test_sign_off_needs_a_claim_waiting_for_it`, `test_sign_off_needs_a_handler_who_can_approve` |
| VC-19 | FR-LC-09, EC-09 | Two requests at once: one change happens. A payment as the database is reseeded changes nothing | `test_two_starts_at_once`, `test_two_decisions_at_once`, `test_the_same_decision_twice_at_once`, `test_two_payments_at_once`, `test_two_sign_offs_at_once`, `test_two_failures_at_once`, `test_a_payment_as_the_database_is_reseeded` |
| VC-29 | FR-LC-10, FR-LC-11, EC-19, EC-20 | A first failure returns the claim with its steps and refuses a late step. A second leaves it for a handler. A failure needs a reason and a known claim | `test_a_failed_claim_goes_back_to_the_queue_with_its_steps`, `test_a_claim_that_fails_twice_is_left_for_a_handler`, `test_a_failure_needs_a_reason_and_a_known_claim`, `test_every_move_not_allowed_is_refused` |
| VC-62 | FR-LC-12 | A new run marks the one that stopped and leaves its claim. The unfinished claims are listed in full, and no others. A run created twice, or 8 times at once on SQLite, is a new run each time, and only the last one is running. A step, a piece of work and a model call sent again are recorded again | `test_a_new_run_marks_the_one_that_stopped_and_leaves_its_claim`, `test_list_unfinished_claims`, `test_only_the_last_run_created_is_running`, `test_each_request_adds_its_own_row` |
| VC-72 | FR-LC-04 | The same decision again changes nothing, and any other is refused. A decided claim can't fail or go back | `test_a_repeated_decision_changes_nothing`, `test_a_repeated_decision_on_a_held_claim_changes_nothing`, `test_a_decided_claim_cant_fail_or_go_back` |
| VC-75 | FR-PAY-08, FR-AGT-28, F-14 | The backend tells the agent at the address in its settings. With the agent's service down the sign-off still succeeds, and the claim is paid when the service starts or by the next dispatch | `test_the_agent_is_told_at_the_address_in_the_settings`, `test_a_sign_off_stands_when_the_agent_is_down`, `test_a_sign_off_while_the_service_is_down_is_paid_when_it_starts`, `test_a_sign_off_while_the_service_is_down_is_paid_by_the_next_run` |
| VC-63 | FR-PAY-07, FR-DATA-04 | The manual's three worked examples and each limit give the payouts worked out by hand. The sign-off limit comes from the settings. A calculation changes nothing, and refuses an unknown claim, an unknown benefit, negative amounts, and a hotel or meals line without its length | `test_payouts`, `test_the_calculation_shows_each_step`, `test_the_sign_off_limit_comes_from_the_company_settings`, `test_a_calculation_changes_nothing`, `test_a_calculation_needs_a_known_claim_and_valid_lines`, `test_a_line_paid_by_time_needs_its_length` |
| VC-28 | FR-LC-08, F-03 | Only an in-progress claim returns, with its steps | `test_a_stuck_claim_returns_to_the_queue_with_its_steps`, `test_every_move_not_allowed_is_refused` |
