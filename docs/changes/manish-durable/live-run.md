# The full live run of December 25, 2026

The evidence for the full, scored run in phase 6 of `plan.md` (D-03), copied from the terminal. `docs/STATUS.md` explains the results.

- **Started:** 10:41 UTC, on Supabase, after a reseed.
- **Model:** `deepseek/deepseek-v4.1-flash`, the default, at low reasoning effort.
- **Code:** what commit `c4111f8` holds, which was committed after the run. Only one line of the product's code changed after the run started: a type annotation in `agent/service.py`, which the run doesn't use.
- **Since then:** the review's fixes changed how the backend checks values, how a run reports a claim it can't settle, and how the agent's service starts. The instructions, the model, the agent's tools and the amounts the payout rules give haven't changed. A hotel with no nights, or meals with no hours, is now refused, where it used to pay $0. When the backend refuses a malformed value, its reply to the model no longer repeats that value.

## `uv run -m agent`

```text
Seeded 25 claims, 50 policies, 49 customers and 3 handlers into Supabase
CLM-1001  approve  $420.00  paid
CLM-1002  approve  $580.00  paid
CLM-1003  approve  $3,750.00  waiting for sign-off
CLM-1004  approve  $186.00  paid
CLM-1005  approve  $243.00  paid
CLM-1006  approve  $425.00  paid
CLM-1007  approve  $50.00  paid
CLM-1008  approve  $2,240.00  waiting for sign-off
CLM-1009  approve  $930.00  paid
CLM-1010  decline  $0.00
CLM-1011  approve  $1,150.00  waiting for sign-off
CLM-1012  decline  $0.00
CLM-1013  decline  $0.00
CLM-1014  approve  $605.00  paid
CLM-1015  decline  $0.00
CLM-1016  decline  $0.00
CLM-1017  refer  $0.00
CLM-1018  refer  $0.00
CLM-1019  approve  $210.00  paid
CLM-1020  approve  $240.00  paid
CLM-1021  approve  $825.00  paid
CLM-1022  approve  $155.00  paid
CLM-1023  refer  $0.00
CLM-1024  refer  $0.00
CLM-1025  approve  $71.00  paid
All 25 waiting claims worked. Here's the summary for the handlers:

**Run 1 summary — UnderCover Travel Insurance queue**

Worked **25 claims** (CLM-1001 through CLM-1025), the full run cap of 25 new claims. No claims were left for a handler due to repeated failures; the queue is now empty of waiting claims.

**Approved: 16**
- CLM-1001 ($420.00) — paid
- CLM-1002 ($580.00) — paid
- CLM-1003 ($3,750.00) — **waiting for sign-off**
- CLM-1004 ($186.00) — paid
- CLM-1005 ($243.00) — paid
- CLM-1006 ($425.00) — paid
- CLM-1007 ($50.00) — paid (partial)
- CLM-1008 ($2,240.00) — **waiting for sign-off**
- CLM-1009 ($930.00) — paid
- CLM-1011 ($1,150.00) — **waiting for sign-off**
- CLM-1014 ($605.00) — paid
- CLM-1019 ($210.00) — paid
- CLM-1020 ($240.00) — paid
- CLM-1021 ($825.00) — paid
- CLM-1022 ($155.00) — paid
- CLM-1025 ($71.00) — paid

**Declined: 5**
- CLM-1010, CLM-1012, CLM-1013, CLM-1015, CLM-1016

**Referred: 4**
- CLM-1017, CLM-1018, CLM-1023, CLM-1024

**Awaiting handler sign-off (3):** CLM-1003 ($3,750.00), CLM-1008 ($2,240.00), CLM-1011 ($1,150.00).

**Left for a handler:** none — every claim was decided on the first attempt, so nothing was bounced back to the queue.
exit 0 after 1260 s
```

A script that counted connections during the run printed `connections: samples {6: 109, 7: 138} max 7
`. That leaves out the script's own connection. With it, the most was 8.

## `uv run -m scoring`

The 25 lines it prints first, one for each claim, are left out here, because they show the handlers' decisions, which stay in `data/evals/` (SEC-03).

```text
hard      5 claims  decision 80%  payout 80%
manual    5 claims  decision 80%  payout 80%
routine  15 claims  decision 100%  payout 100%

Headline (25 claims): decision 92% (target 90%), payout 92% (target 85%)
Handler-declined claims approved: 0 (target 0)
Reasons of two or three sentences: 10 of 25
Sections that name the wording: 25 of 25
Targets met
scoring exit 0
```
