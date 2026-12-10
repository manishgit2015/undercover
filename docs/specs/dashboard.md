# Dashboard

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the handlers' screens: the queue, a claim, sign-off and the instructions.

## Requirements (FR-UI)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-UI-01 | The queue page (`/`) must show a count of claims in each of the four states, and one line per claim: id, customer, type, summary, amount claimed, date submitted, state, decision and payout | VC-40 |
| FR-UI-02 | The claim page (`/claims/:claimId`) must show the claim in full: the story, the items, every document, the policy, the customer's earlier claims, the decision with its section and reason, and the payment with who signed it off | VC-41 |
| FR-UI-03 | The claim page must show the agent's steps in order, adding new ones as the agent works. Tool results may be folded | VC-42 |
| FR-UI-04 | A claim `waiting_for_sign_off` must show a sign-off form that lists only the handlers allowed to approve over the limit. If the backend refuses, the form must show its reason | VC-45 |
| FR-UI-05 | The instructions page (`/instructions`) must show what `get_instructions` returns, and must offer no way to change it | VC-43 |
| FR-UI-06 | The queue and claim pages must refresh from the backend every 2 seconds. A claim page must stop refreshing if the claim isn't found | VC-44 |
| FR-UI-07 | An unknown claim must show "not found", an unknown page "Page not found", and a failed load an error message, never a blank screen | The App tests |
| FR-UI-08 | The screens must follow `BRAND.md` in light and dark mode, and show money as US dollars to the cent, such as $1,250.00 | VC-46 |

## Workflows

**W-03: Watch a claim.** A handler opens a claim while the agent works. Within one refresh (2 seconds), each new step appears, and then the decision and the payment.

**W-04: Sign off a held payout.** A handler opens a claim that is waiting for sign-off, sees the payout and the reason, picks their name and signs off, with the mouse or the keyboard. The claim shows as paid, signed off by that handler, and decided.

**W-05: Read the instructions.** A handler opens Instructions and reads what the agent is told, followed by the policy wording.

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-40 | FR-UI-01 | Queue counts and lines | `shows the queue with counts by state`, e2e `the queue lists every claim` |
| VC-41 | FR-UI-02 | A claim in full | `shows a claim in full`, e2e `a claim opens from the queue` |
| VC-42 | FR-UI-03 | New steps appear as the agent works | `shows new steps and the decision as the agent works`, e2e `the claim page shows the agent at work` |
| VC-43 | FR-UI-05, SEC-08 | Instructions shown read only, and no write operation exists | `shows the agent's instructions read only`, `test_nothing_writes_the_instructions_or_the_wording` |
| VC-44 | FR-UI-06 | Refresh every 2 seconds, and stop on 404 | `says when a claim doesn't exist, and stops asking for it` |
| VC-45 | FR-UI-04, NFR-A11Y-01 | Sign-off form, its refusal message, and keyboard use | `lets a handler sign off a held payment`, `shows why a sign-off was refused`, e2e `a handler signs off a payout over the limit`, e2e `a handler signs off with the keyboard alone` |
| VC-46 | FR-UI-08 | Money format and both color modes | `formats money in US dollars`, e2e `the queue follows the brand in dark mode` |
