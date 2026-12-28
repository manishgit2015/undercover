# Assumptions, approvals and open questions

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers what the specification assumes, who approved what, and the questions still open.

## Assumptions

| ID | Assumption | Effect if wrong |
| --- | --- | --- |
| A-02 | One agent command at a time against one backend process (NFR-CONC-01, FR-AGT-29) | The server database and the durable state are there now (ADR-19, ADR-20). Several runs would also need a way to share out the unfinished claims |
| A-03 | All data is invented, so sending it to a model provider and keeping it in steps is acceptable | Q-13 must be settled before any real data |
| A-04 | The product runs on one machine, reached only from localhost | Transport security, and a sign-in for reading and for the agent's own calls, would be needed at once |
| A-05 | "Sign-off" means the handler confirms the payout as approved. Handlers can't change the payout or overturn the decision | A change-or-reject flow would be new scope (Q-06) |
| A-06 | The handlers' decisions in `data/evals/` are the reference for accuracy, and they're correct | The accuracy targets would need a different reference |

## Approvals

The head of claims operations approves scope, business rules and accuracy targets. The forward deployed engineer approves security, data protection and operational readiness for the pilot (Q-16), and approves each change's plan.

| Area | Approver | Decision | Date |
| --- | --- | --- | --- |
| This version of the specification | Forward deployed engineer | Approved | December 10, 2026 |
| The previous version of the specification | Forward deployed engineer | Approved | December 8, 2026 |
| Scope and functional requirements | Head of claims operations | Pending | |
| Accuracy targets (NFR-QUAL-01, Q-01, Q-02) | Head of claims operations | Accepted by the reviewer. Manual claims counted from change `manish-harness`, as the head of claims operations asked in its intent. The owner's confirmation of the targets pending | December 8, 2026 (reviewer), December 10, 2026 (manual claims) |
| Limit boundary: exactly $1,000.00 is not held (Q-03) | Head of claims operations | Accepted by the reviewer. The owner's confirmation pending | December 8, 2026 (reviewer) |
| Accepted risks: no sign-in, sign-off without identity (Q-05) | Forward deployed engineer | Accepted for the pilot. Ended by change `manish-improve`, which brings sign-in | December 8, 2026 |
| ADR-07 (a), ADR-08 (a), ADR-09, ADR-10 and ADR-11 | Forward deployed engineer | Accepted, with change `manish-mvp`'s plan | December 8, 2026 |
| Change `manish-harness`: its plan, decisions D-01 to D-17, ADR-12 to ADR-16, the changes to the specification and to `REVIEW.md`, the instructions moved to `backend/instructions/`, and the live runs' spend | Forward deployed engineer | Approved, with the plan | December 10, 2026 |
| Change `manish-durable`: its plan, decisions D-01 to D-19, its changes to the specification, `REVIEW.md`, the claim agent's instructions and the build configuration, its connections to Supabase and Langfuse, and its live runs, one of them full and scored | Forward deployed engineer | Approved, with the plan | December 25, 2026 |
| Change `manish-durable`: updating `package-lock.json` with `npm audit fix`, for the `parse5` advisory | Forward deployed engineer | Approved | December 25, 2026 |
| Change `manish-durable`: fixing the review's findings F-1 to F-11, with the changes to the specification they need, and refusing a second agent command (decision D-20) | Forward deployed engineer | Approved | December 26, 2026 |
| Change `manish-durable`: saving once, not after every step, when only the payment of a signed-off claim is left (decision D-21) | Forward deployed engineer | Approved | December 26, 2026 |
| Change `manish-durable`: documenting, not fixing, that a line of several items can hide one over the limit (decision D-22, half of finding F-11). The risk is accepted for now: a claim with such a line could be overpaid | Forward deployed engineer | Approved | December 26, 2026 |
| Change `manish-durable`: leaving the handlers' decisions that earlier commits of its documents hold in the git history (finding F-14) | Forward deployed engineer | Approved | December 26, 2026 |
| Change `manish-durable`: the runbook's line on a claim whose payment wasn't confirmed, in `operations.md` and FR-AGT-15 (finding F-24) | Forward deployed engineer | Approved | December 26, 2026 |
| Change `manish-durable`: the changes to the specification made after its first review, for findings F-12 to F-22 | Forward deployed engineer | Approved | December 26, 2026 |
| Change `manish-durable`: accepting `live-run.md` as the record of the full live run and its score, which the review agent can't rerun. The score wasn't run again | Forward deployed engineer | Approved | December 26, 2026 |
| Change `manish-swarm`: its plan, decisions D-01 to D-14, its changes to the specification, `REVIEW.md`, `pyproject.toml` and `uv.lock`, removing `backend/instructions/queue.md`, one reseed of Supabase, and the live runs in its phase 6 | Forward deployed engineer | Approved, with the plan | December 27, 2026 |
| The scores of change `manish-swarm` with GPT-6 Luna as the default model: the queue below every target in NFR-QUAL-01, and the held-out claims below one (RB-14), for acceptance criterion 5 | Head of claims operations | Pending. The forward deployed engineer reported on December 27, 2026 that they accepted these scores. `REVIEW.md` blocks the release until their own words are recorded here (RB-14). That won't confirm the targets themselves | |
| Change `manish-swarm`: accepting `live-run.md` as the record of its live runs and their scores, with the two evaluations run after the last review, which the review agent can't rerun (RB-11) | Forward deployed engineer | Approved | December 27, 2026 |
| Change `manish-swarm`: the changes to the specification made after its first review, for its findings F-1 to F-20. They change SEC-03, SEC-05, FR-EVAL-02, FR-EVAL-10, FR-AGT-23, FR-AGT-30, OBS-07, EC-28, W-06, VC-24, VC-71, VC-79, the coverage in NFR-MAINT-01, acceptance criterion 7 and the `record_run_claims` row in `api.md`. They add NEG-15, VC-95 and VC-96, with their rows in the matrix and index in `SPEC.md`. The results of the two later evaluations change NFR-QUAL-01, NFR-PERF-01 and acceptance criteria 5 and 7 | Forward deployed engineer | Approved | December 27, 2026 |
| Change `manish-swarm`: the changes to the specification made after its fourth review, for its findings F-23 to F-25. They reword NEG-10 as SEC-03 is worded, add EC-35, with its place in `SPEC.md`'s index, and add tests to VC-62 and VC-95 | Forward deployed engineer | Approved | December 27, 2026 |
| Change `manish-swarm`: accepting a test in place of another live kill, for the claim that wasn't carried on (EC-33, VC-69). It wasn't tried again live | Forward deployed engineer | Approved | December 27, 2026 |
| Change `manish-swarm`: a second evaluation of the evaluation set with 25 claim agents, because the fault it found spoiled the first | Forward deployed engineer | Approved, and run | December 27, 2026 |
| Change `manish-swarm`: an evaluation of all 25 held-out claims (FR-EVAL-05), which the plan didn't cover | Forward deployed engineer | Approved, and run | December 27, 2026 |
| Change `manish-swarm`: the improvements to `REVIEW.md` and `AGENTS.md` in section 7 of its plan | Forward deployed engineer | Approved | December 27, 2026 |
| Change `manish-improve`: its plan, the recommendations in its section 2, decisions D-02 to D-25, the changes to the specification in its section 6 and the wording for `REVIEW.md` and `CODE_STANDARDS.md` in its section 7, its new connections to Supabase Auth and to the judge, and its live runs | Forward deployed engineer | Approved, with the plan ("Approve as recommended") | December 28, 2026 |
| ADR-06 | Forward deployed engineer, with the business owner | Pending | |
| Data sent to the model provider (Q-13) | Forward deployed engineer | Pending | |
| The design review of December 28, 2026, on three points that change how existing pages work or the brand: whether a sign-off asks first, naming the amount; whether claims that need a handler come first in the queue; and whether the Cerulean and Raspberry chips keep white text, whose contrast is 3.96:1 and 3.62:1 against the 4.5:1 that WCAG AA asks for | Forward deployed engineer, with the brand's owner for the chips | Pending | |
| The scores of change `manish-improve`, with version 1 of the configuration in use (RB-14), for acceptance criterion 5: the queue below the decision's target, and the held-out claims below the decision's and the payout's | Head of claims operations | Pending | |
| Change `manish-improve`: accepting `live-run.md` as the record of its live runs and their scores, which the review agent can't rerun (RB-11). This accepts the record, not the scores | Forward deployed engineer | Approved ("Approve all three") | December 28, 2026 |
| Change `manish-improve`: fixing its first review's findings F-3 to F-11 | Forward deployed engineer | Approved ("Fix them all") | December 28, 2026 |
| Change `manish-improve`: the changes to the specification made after its first review, as they stand at commit `4a9512d`. They reword FR-EVAL-02, SEC-14, FR-UI-15, W-04, FR-IMP-16, FR-IMP-17, F-20, VC-97, VC-98 and VC-105, add EC-40, and describe the improver in sections 1.2, 1.4 and 1.5 of `SPEC.md` | Forward deployed engineer | Approved ("Approve all three") | December 28, 2026 |
| Change `manish-improve`: how phase 4 differs from the approved design, listed at the end of that phase in section 5 of its plan | Forward deployed engineer | Approved ("Approve all three") | December 28, 2026 |
| Operational readiness (`specs/operations.md`) | Forward deployed engineer | Pending | |

## Open questions

Resolved questions stay in the table, so their IDs and reasoning aren't lost.

| ID | Question | Why it matters | Options | Status |
| --- | --- | --- | --- | --- |
| Q-01 | What accuracy counts as "as accurately as our handlers do"? | Without a number, BN-07 can't be tested | Decision ≥ 90%, payout ≥ 85%, no handler-declined claim approved, on the queue and then the held-out set | Resolved by the reviewer, December 8, 2026. The owner's confirmation pending |
| Q-02 | Do claims that need the claims manual count toward accuracy? | The agent couldn't see the manual in the pilot | Yes, against the same targets, now the agent reads the manual. The report still breaks the results down by difficulty | Resolved by the forward deployed engineer, December 10, 2026, in change `manish-harness`. Replaces the reviewer's answer of December 8, 2026: reported separately, with no target |
| Q-03 | Is exactly $1,000.00 under or over the limit? | Decides which claims need a handler | Exactly $1,000.00 isn't held | Resolved by the reviewer, December 8, 2026 |
| Q-04 | Is queue order claim id order? | Defined the order of FR-AGT-08 | No: a dispatch takes the oldest submitted first, then goes by claim id (change `manish-swarm`, decision D-09). This replaces A-01, which took id order for arrival order | Settled on December 27, 2026 |
| Q-05 | Is it accepted that anyone with the dashboard can sign off as any allowed handler? | The sign-off record can't prove who signed off | Accepted for the pilot | Resolved by the reviewer, December 8, 2026. Since change `manish-improve` a handler signs in, and a sign-off records who did |
| Q-06 | What happens to a referred claim? | Referred claims need a person, but no next step is defined | (a) It shows as decided with "Refer", as built. (b) A separate "referred" state the handlers can work | Open, not blocking |
| Q-07 | Should the backend refuse a payout above the amount claimed or above the plan's maximum? | The agent can overpay, and only the $1,000 hold catches large mistakes | (a) Refuse above the amount claimed. (b) Also refuse above the plan's benefit maximum. (c) Leave it to scoring. Proposed: (a) | Open, not blocking |
| Q-08 | Should `section` be refused when it isn't one of the wording's sections? | Nothing refuses it today | (a) Validate against the 12 section titles. (b) Report it in scoring, as built | Open on (a). (b) is built |
| Q-09 | Is "two or three sentences" a hard rule? | Enforcing it in the API would refuse otherwise good decisions | Measured in scoring, not enforced | Settled with change `manish-mvp`: measured in scoring. 10 of 25 on December 25, 2026, and 25 of 25 on December 27, with GPT-6 Luna |
| Q-10 | Keep money as floats? | Rounding risk is small at these amounts | ADR-06 | Open, not blocking |
| Q-11 | Should the backend URL be configurable in the agent and scoring? | Only matters off one machine | Not needed while everything runs on one machine | Open, not blocking |
| Q-12 | Should the agent be measured against the injected claim in `data/security/`? | Tests whether claim content can steer the agent. The payment controls hold regardless | (a) Add it to scoring as a separate security check. (b) Leave it for the security build | Open, not blocking |
| Q-13 | May claim data, including names, be sent to an outside model provider and to Langfuse, and how long are steps and traces kept? | A privacy decision UnderCover hasn't made | UnderCover's call | Open. Blocking before any real data |
| Q-14 | Should an operator be able to return a stuck claim to the queue? | One failed run used to mean a full reseed | ADR-08 | Resolved: `return_claim`, December 8, 2026. Since change `manish-harness`, a failed claim goes back on its own (FR-AGT-15) and the next run recovers a stopped one (FR-LC-12), so `return_claim` is needed only to work a stuck claim sooner |
| Q-15 | Should a sign-off record the handler's id as well as their name? | Names can change, and ids identify the record | Yes: the id is kept and the name shown | Resolved by the forward deployed engineer, December 28, 2026, in change `manish-improve` (decision D-11) |
| Q-16 | Who approves security, data protection and operational readiness? | The approvals table needs an owner | The forward deployed engineer, for the pilot | Resolved, December 8, 2026 |
| Q-17 | May the held-out claims be served to the agent? | SEC-03 said nothing in `data/evals/` may be read by the backend, and the held-out claims live there. Without this, NFR-QUAL-01 couldn't be measured on the held-out set | (a) Clarify SEC-03: it protects the handlers' decisions. (b) Score the queue only | Resolved by the forward deployed engineer, December 27, 2026, in change `manish-swarm` (decision D-03): (a). An evaluation works copies of them, and the labels never reach the agent |
| Q-18 | Which accuracy must a new version of the claim agent reach? | The improver's rounds keep a version above a floor, 60% to start with, while NFR-QUAL-01 asks for 90% on decisions and 85% on payouts | (a) The floor decides what a round may keep, and NFR-QUAL-01 still decides a release. (b) Raise the floor to the targets | Open: a question for the head of claims operations. (a) is being built, as the forward deployed engineer approved on December 28, 2026 |
| Q-19 | Is 15% the right noise for the time per claim? | Two evaluations of the same version differed by 20% in time per claim, and two of another by 19%, on December 28, 2026. A round could keep a version for a gain in time that's only chance | (a) Raise the noise above 20% on the Settings page. The tolerance is 25% now. (b) Leave it, since a round compares averages of two evaluations. Proposed: (a) | Open, not blocking: a question for the forward deployed engineer |
