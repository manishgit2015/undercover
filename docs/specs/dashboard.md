# Dashboard

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the handlers' screens: the queue and the latest dispatch, a claim and what the agent read, sign-off, the scoreboard and its evaluations, and the instructions.

## Requirements (FR-UI)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-UI-01 | The queue page (`/`) must show a count of claims in each of the five states, a "Latest dispatch" panel (FR-UI-09), and one line per claim: id, customer, type, summary, amount claimed, date submitted, state, decision and payout | VC-40 |
| FR-UI-02 | The claim page (`/claims/:claimId`) must show the claim in full: the story, the items, every document, the policy, the customer's earlier claims, the decision with its section and reason, and the payment with who signed it off and when. A claim that has failed must show how many times and the last reason, and a claim left for a handler must say so where the decision would be | VC-41, VC-48 |
| FR-UI-03 | The claim page must show the agent's steps in order, adding new ones as the agent works. Tool results and the sections read may be folded. A `read` step is labeled "Read" with the section's document, number and title | VC-42, VC-47 |
| FR-UI-04 | A claim `waiting_for_sign_off` must show a sign-off form that lists only the handlers allowed to approve over the limit. If the backend refuses, the form must show its reason. Once signed off and until it's paid, the claim must say who signed off, when, and that the agent is paying it, and refresh every second. It must show as paid within 5 seconds of the sign-off, with the agent's service running | VC-45. December 25, 2026, on Supabase: 3.4 to 3.5 seconds |
| FR-UI-05 | The instructions page (`/instructions`) must show what `get_instructions` returns, the claim agent's instructions, and must offer no way to change them | VC-43 |
| FR-UI-06 | The queue page, its run panel, the scoreboard, an evaluation and the claim page must refresh from the backend every 2 seconds. A claim or an evaluation page must stop refreshing if it isn't found, and asks for the claim's steps only once the claim is found. The run panel keeps refreshing before the first dispatch, so a new one appears without a reload | VC-44, VC-49 |
| FR-UI-07 | An unknown claim or evaluation must show "not found", an unknown page "Page not found", and a failed load an error message, never a blank screen | The App tests |
| FR-UI-08 | The screens must follow `BRAND.md` in light and dark mode, and show money as US dollars to the cent, such as $1,250.00 | VC-46 |
| FR-UI-09 | The run panel must show the latest dispatch: its status, when it started, how many claim agents work at once, its model and reasoning effort, its model cost, its time once it has finished, and each of its claims with where it stands, its cost and its time. When the dispatch ends, it must show a summary from the records: how many claims were approved, declined and referred, each payout waiting for a sign-off, and each claim left for a handler, still in progress or still waiting. Model costs have four decimals, such as $0.0041, and one that wasn't reported says so. Before the first dispatch it says "No dispatch yet" | VC-49 |
| FR-UI-10 | The claim page must have a "What the agent read" panel that lists each section the agent read once, the wording's first and then the manual's, in section order, each opening to the section's text | VC-47 |
| FR-UI-11 | The run panel must have a form that starts a dispatch: the number of claim agents at once, from 1 to 25 and 3 to start with, and a button. It must work from the keyboard. If the start is refused, or the agent's service isn't running, the form must say why | VC-86 |
| FR-UI-12 | The scoreboard (`/scoreboard`) must list the evaluations, newest first: when each started, its set and whether it's the tiny five, how many claim agents worked at once, its model and reasoning effort, its status and every measure in FR-EVAL-10, with the time of the whole run. One that's running says it's scored when it finishes, and one that stopped says so and has no scores. A form must start an evaluation with the set, all of it or the tiny five, and the number of claim agents, and explain a refusal as FR-UI-11 does | VC-91 |
| FR-UI-13 | An evaluation's page (`/scoreboard/:runId`) must show its settings and measures, and each claim with the handler's decision and payout beside the agent's, the agent's reason, what the mistake cost, the model's cost and the time. A miss must be marked in words as well as color, "Wrong decision" or "Wrong payout", and each claim must link to its page. A claim with no decision is marked only once the evaluation finishes, and says that it counts as a referral | VC-92 |
| FR-UI-14 | The claim page of an evaluation's copy must say which evaluation it belongs to, with a link, and must have no sign-off form. A held one says that nobody signs it off and that it's never paid | VC-93 |

## Workflows

**W-03: Watch a claim.** A handler opens a claim while the agent works. Within one refresh (2 seconds), each new step appears, including each section the agent reads, which is added to "What the agent read", and then the decision and the payment.

**W-08: Watch a dispatch.** A handler opens the queue while a dispatch works. The run panel lists its claims, and within one refresh each one's state, cost and time change as its claim agent works. When the dispatch finishes, its summary appears, with a link to each claim that needs a handler.

**W-09: Start a dispatch.** On the queue page, a handler chooses how many claim agents work at once and starts a dispatch. The form says when it was started, and within a few seconds the panel shows the new dispatch and its claims. If a run is already going, or the agent's service isn't running, the form says so and nothing starts.

**W-11: Compare evaluations.** On the scoreboard, a handler chooses the claims and how many claim agents work at once, and starts an evaluation. It appears within a few seconds, and its scores when it finishes. They compare it with the ones below, open it, and go from a miss to the claim's page to see what the agent did.

**W-04: Sign off a held payout.** A handler opens a claim that is waiting for sign-off, sees the payout and the reason, picks their name and signs off, with the mouse or the keyboard. The claim says "Signed off by Dana Whitfield at 3:04:12 PM. The agent is paying the claim.", then, within a few seconds, shows as decided and paid, with the handler and the time of the sign-off.

**W-05: Read the instructions.** A handler opens Instructions and reads what the agent is told about working a claim.

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-40 | FR-UI-01 | Queue counts in five states and lines | `shows the queue with counts by state`, e2e `the queue lists every claim` |
| VC-41 | FR-UI-02 | A claim in full | `shows a claim in full`, e2e `a claim opens from the queue` |
| VC-42 | FR-UI-03 | New steps appear as the agent works | `shows new steps and the decision as the agent works`, e2e `the claim page shows the agent at work` |
| VC-43 | FR-UI-05, SEC-08 | Instructions shown read only, and no write operation exists | `shows the agent's instructions read only`, `test_nothing_writes_the_instructions_or_the_wording` |
| VC-44 | FR-UI-06 | Refresh every 2 seconds, and stop on 404 | `says when a claim doesn't exist, and stops asking for it` |
| VC-45 | FR-UI-04, NFR-A11Y-01 | Sign-off form, its refusal message, and keyboard use | `lets a handler sign off a held payment`, `shows why a sign-off was refused`, e2e `a handler signs off a payout over the limit`, e2e `a handler signs off with the keyboard alone` |
| VC-46 | FR-UI-08 | Money format, dates and times, and both color modes, including the run panel's in dark mode | `formats money in US dollars`, `formats a moment with its date and time`, e2e `the queue follows the brand in dark mode` |
| VC-47 | FR-UI-03, FR-UI-10 | The sections read are listed once each, in order, and open to their text. Read steps are labeled. Nothing read yet says so | `lists the sections the agent read, each once`, `says when the agent hasn't read anything`, `reads a section's heading and text`, `keeps a heading it doesn't recognize`, e2e `the claim page lists the sections the agent read` |
| VC-48 | FR-UI-02 | A failed claim shows its failures and last reason, and a claim left for a handler says so | `shows a claim's failures and the last reason`, `shows a claim that failed once`, `says how often a claim failed` |
| VC-49 | FR-UI-06, FR-UI-09 | The run panel shows a running dispatch's claims, cost and times, and a finished one's summary, "No dispatch yet" on a 404, and an error when it can't load. A dispatch played out through the API appears without a reload and follows each change | `shows a running dispatch with each claim, the cost and the time`, `shows a finished dispatch's summary from the records`, `says when there's no dispatch yet`, `shows an error when the dispatch can't load`, `formats a model's cost to a hundredth of a cent`, `formats a length of time`, `labels runs`, e2e `the queue page follows a dispatch to its summary` |
| VC-86 | FR-UI-11, NFR-A11Y-01 | The form sends N, shows a refusal's reason, and doesn't send an N over 25. From the keyboard, a start reaches the stand-in for the agent's service with N | `starts a dispatch with the number of claim agents chosen`, `shows why a dispatch wasn't started`, `starts no dispatch with more than 25 claim agents`, e2e `a dispatch started on the queue page reaches the agent` |
| VC-91 | FR-UI-12, NFR-A11Y-01 | The list shows every measure of a finished evaluation, and says why a running or a stopped one has none. The form sends the set, `tiny` and N, which reach the stand-in for the agent's service, and shows a refusal's reason. In the browser, light and dark mode: December 27, 2026 | `lists the evaluations with every measure`, `starts an evaluation with the claims and the agents chosen`, `shows why an evaluation wasn't started`, `shows an error when the scoreboard can't load`, e2e `an evaluation started on the scoreboard reaches the agent` |
| VC-92 | FR-UI-13 | Each claim shows both decisions, a wrong decision, a wrong payout and an undecided claim. An evaluation played out through the API appears on the scoreboard, and opens to its claims | `shows each claim beside the handler's decision, and marks the misses`, `scores no undecided claim until the evaluation finishes`, `says when an evaluation doesn't exist or can't load`, e2e `the scoreboard follows an evaluation to its scores` |
| VC-93 | FR-UI-14 | A held copy and an undecided one, with no form | `shows a held copy with no way to sign it off`, `shows a copy the agent hasn't decided`, e2e `the scoreboard follows an evaluation to its scores` |
