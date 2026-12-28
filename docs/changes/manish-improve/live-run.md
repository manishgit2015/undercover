# The live runs of December 28, 2026

The record of phase 6's runs, on Supabase after one reseed, with `openai/gpt-6-luna` at low reasoning effort throughout and 25 claim agents at once. `docs/STATUS.md` says what they mean. Scores are totals only (SEC-03): `uv run -m scoring` and the scoreboard show which claims were missed, until the next reseed.

## The runs

| Run | What it was | Version | Took | Cost | Decision accuracy | Accuracy | Cost of mistakes | Straight through | Grade, of 3 | Time per claim |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Evaluation set | 1 | 126 s | $0.0296 | 84% | 80% | $784 | 92% | 1.05 | 104 s |
| 2 | Held-out set | 1 | 103 s | $0.0265 | 80% | 80% | $4,666 | 88% | 1.15 | 88 s |
| 3 | Held-out set | 1 | 107 s | $0.0271 | 84% | 84% | $1,716 | 84% | 1.18 | 73 s |
| 4 | Evaluation set | 2 | 108 s | $0.0275 | 84% | 84% | $371 | 76% | 1.16 | 94 s |
| 5 | Held-out set | 2 | 85 s | $0.0266 | 88% | 88% | $1,666 | 88% | 1.20 | 72 s |
| 6 | Held-out set | 2 | 96 s | $0.0263 | 84% | 80% | $3,236 | 88% | 1.22 | 77 s |
| 7 | Evaluation set | 3 | 112 s | $0.0267 | 92% | 88% | $571 | 84% | 1.21 | 92 s |
| 8 | Held-out set | 3 | 111 s | $0.0268 | 80% | 80% | $4,666 | 88% | 1.12 | 96 s |
| 9 | Held-out set | 3 | 92 s | $0.0266 | 84% | 84% | $1,716 | 84% | 1.18 | 80 s |
| 10 | Dispatch of the queue | 1 | 109 s | $0.0278 | 88% | 88% by `scoring` | | 84% | | 79 s |

- Runs 1 to 3 and 4 to 6 belong to round 1, and 7 to 9 to round 2, which took version 1's scores from round 1.
- Every claim was decided, and every explanation graded. No run approved a claim that the handlers declined.
- One claim's agent, in run 3, ended without a decision. Its claim was tried again and decided, as F-04 says.

## The rounds

| | Round 1 | Round 2 |
|---|---|---|
| Recipe followed | 1 | 2 |
| First proposal | Several rules at once, one of them written around a single claim. Rejected, with the reason below | One general rule, on repeat claims. Approved |
| After the rejection | One general step, on checking the evidence. Approved | |
| Version tried | 2 | 3 |
| Accuracy on the held-out claims, before and after | 82%, 84% | 82%, 82% |
| Grade | 1.17, 1.21 | 1.17, 1.15 |
| Cost per claim | $0.0011, $0.0011 | $0.0011, $0.0011 |
| Time per claim | 81 s, 74 s | 81 s, 88 s |
| Verdict | Rolled back: "No measure improved by more than the noise." | The same |
| New recipe | Version 2, approved | Version 3, approved |
| Cost: improver, evaluations, judge | $0.0030, $0.1637, $0.0045 | $0.0028, $0.0801, $0.0023 |
| In all | $0.1712 | $0.0852 |

The rejection's reason: "This bundles several rules, and one of them is written around a single claim's item. Propose one general rule about the evidence a claim needs, in a sentence or two, and keep the steps short." The next proposal came 12 seconds later and followed it.

## How far the same version's two held-out runs differed

| Measure | Version 1 | Version 2 | Version 3 | Noise | Tolerance |
|---|---|---|---|---|---|
| Accuracy | 4 points | 8 points | 4 points | 10 points | 10 points |
| Grade | 0.04 | 0.01 | 0.06 | 0.15 | 0.15 |
| Cost per claim | 2% | 1% | 1% | 15% | 100% |
| Time per claim | **20%** | 8% | **19%** | 15% | 25% |

Time moved by more than its noise setting for two of the three versions, with nothing changed. A round compares averages of two runs, which move less than single ones, but a version could still be kept for a gain in time that's only chance.

## The queue

Run 10's 25 claims were 14 approve, 7 decline and 4 refer. `uv run -m scoring` missed one target and exited 1:

| Measure | Result | Target (NFR-QUAL-01) |
|---|---|---|
| Decision matches the handler | 88% (22 of 25) | At least 90%, missed |
| Payout matches the handler | 88% (22 of 25) | At least 85% |
| Handler-declined claims approved | 0 | 0 |
| Routine claims (15) | Decision 93%, payout 93% | |
| Hard claims (5) | Decision 80%, payout 80% | |
| Manual claims (5) | Decision 80%, payout 80% | |
| Reasons of two or three sentences | 24 of 25 | None |
| Sections that name the wording | 25 of 25 | |

Half its claims took under 78 seconds, 95% under 88, and the longest 96. None finished within 60. It used 529,774 tokens.

## The sign-off

- **Without a sign-in,** the backend refused to sign off the held payout (401), and refused to pay it before a sign-off (403).
- **As Marcus Oyelaran,** the claim page showed no sign-off button and said why. All 13 fields of the platform's settings were disabled, with no Save button, and the Improvement page had no button to start a round. These were checked on the pages. That the backend refuses Marcus is covered by tests (`test_sign_off_needs_a_handler_who_can_approve`, `test_marcus_cant_change_a_setting` and `test_marcus_cant_change_the_agent`).
- **As Dana Whitfield,** the same payout was signed off, and paid 3 seconds later. All 25 claims were then decided.

## Checks

- **The answer key:** 9,241 steps were read. None held a reason, or a field, of the handlers' decisions, from either set. No proposal named a claim. The improver's prompts and results held no held-out claim's id, and no held-out reason in full.
- **Langfuse:** its API gave one session for each round's improver, with 45 observations in each, 6 of them model calls.
- **Connections:** at most 9 of Supabase's 15, against the limit of 12, counted every 5 seconds for two hours, over both rounds and the dispatch.
- **Spend:** $0.2842 by our own records, and $0.2842 by OpenRouter's count for the day. The plan expected $0.40.
- **Found and fixed:** on a screen narrower than about 600 pixels the header's links ran off the right edge, so the page scrolled sideways. They now wrap.
