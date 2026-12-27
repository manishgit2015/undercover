# The live runs of December 27, 2026

The record of phase 6's runs, and of the two evaluations that the engineer approved after the last review (runs 5 and 6), on Supabase after one reseed, with `openai/gpt-6-luna` at low reasoning effort. `docs/STATUS.md` says what they mean. Scores are totals only (SEC-03): `uv run -m scoring` and the scoreboard show which claims were missed, until the next reseed.

## The runs

| Run | What it was | Started (UTC) | Took | Cost | Result |
|---|---|---|---|---|---|
| 1 | Dispatch, 3 at once, killed | 13:11:21 | Killed at 13:13:22 | $0.0156 | 13 claims finished, 3 in progress, 9 waiting. Shown as stopped |
| 2 | Dispatch, 25 at once | 13:13:58 | 46 s | $0.0111 | 12 claims, all decided. Their times add up to 383 s |
| 3 | Evaluation, evaluation set, 25 at once | 13:17:33 | 144 s | $0.0198 | Finished, but spoiled by the backend's stall |
| 4 | Evaluation, held-out set, tiny five, 5 at once | 13:23:23 | 31 s | $0.0053 | Finished, with no failure |
| 5 | Evaluation, evaluation set, 25 at once, on the fixed backend | 15:49:51 | 89 s | $0.0278 | Finished, with no failure. Its claims' times add up to 1,843 s |
| 6 | Evaluation, held-out set, all 25, 25 at once | 15:51:36 | 83 s | $0.0267 | Finished, with no failure. Its claims' times add up to 1,758 s |

## The kill

- The first attempt to kill run 1 killed nothing, because the script added the two process ids together. The dispatch went on, and the second attempt, 39 seconds later, killed both processes on port 8002. `npm run dev` stopped the other two servers within 1.3 seconds, and started cleanly afterwards.
- Run 2 started from the queue page. CLM-1007 and CLM-1017 carried on, on the same threads, with no failure counted. CLM-1013 didn't: it was failed with "The agent ended without a decision" and started afresh on a new thread.
- **Why:** LangGraph saves what a node returned, then the checkpoint of the step after it. The kill fell between the two. The graph's `next` then lists nothing, because the node is done, and `carry_on` took that to mean the work had ended. It now looks at the graph's tasks, which still list the node.
- **Checked:** a test that kills a claim before each of its first seven checkpoints, which failed before the fix. And, read only, the saved thread of CLM-1013 on Supabase, which showed no `next` and one task. A second live kill wasn't run, because it needs another reseed.

## The stall

- Run 3 had 21 claims fail twice with "ReadTimeout: timed out". The backend's log has 51 timeouts of 30 seconds, each waiting for one of its 4 connections.
- **Why:** each request took one of the server's 40 threads, then waited there for a connection. With 25 claim agents reading several sections each at once, waiting requests held all 40, and the 4 requests with a connection had no thread to finish on.
- **Reproduced** with no model, on SQLite with 4 connections: 30 requests at once took 0.3 s, and 80 stalled until the timeout, with 40 answered 500. After the fix 80 took 0.7 s and 325 took 2.7 s, all answered.
- **Rehearsed** with a stub model, 25 claims and 150 ms added to each statement: 71.5 s, no failure, the slowest answer 3.6 s, and 63 s a claim on average.
- **Confirmed live:** runs 5 and 6 had the same load on Supabase, and no request timed out or answered 500.

## Checks

| Check | Result |
|---|---|
| Times of claims worked from the start | 13 in run 1: 23.0 s on average, 28.9 s at most. 10 in run 2: 36.2 s on average, 41.6 s at most. 25 in run 5: 73.7 s on average, 82.9 s at most. 25 in run 6: 70.3 s on average, 79.7 s at most. No claim in runs 5 and 6 took 60 s or less |
| Start times in run 2 | All 12 claims started within 2 seconds of each other |
| Connections of the user `postgres`, without the counter's own | At most 8 in run 1, 9 in run 2, and 8 in runs 4, 5 and 6. In run 3 the count covers only its first 46 seconds: 11 throughout, with the checks connected too. In the 2 minutes after run 2, while the checks were connected too, 11 |
| A sign-off | Answered in 1.1 s, paid after 3.8 s. The other two held claims went on waiting |
| The queue before and after runs 3 to 6 | Identical each time, by a hash of `GET /api/claims` |
| Langfuse, by the tag `dispatch-2` | 529 observations in 12 traces and 12 sessions, for the 12 claims |

## What the first review found

- **A way to the handlers' decisions.** An id written by the model, such as `../evaluations/1`, went into a request's path as it was, and led to that evaluation's results. It's closed (VC-95). A search of all 1,974 steps of these four runs, on December 27, 2026, found no such id, nothing from the labels, and only ordinary ids in the 152 lookups of policies and customers. The same search after runs 5 and 6, of all 3,837 steps and 253 lookups, found the same.
- The other faults it found in the code are fixed too, each with a test that fails without the fix. None changes a figure here.

## The score of the queue

```text
hard      5 claims  decision 80%  payout 80%
manual    5 claims  decision 80%  payout 60%
routine  15 claims  decision 93%  payout 93%

Headline (25 claims): decision 88% (target 90%), payout 84% (target 85%)
Handler-declined claims approved: 1 (target 0)
Reasons of two or three sentences: 25 of 25
Sections that name the wording: 25 of 25
Targets missed
```

## The scores of runs 5 and 6

| Measure | Run 5, evaluation set | Run 6, held-out set |
|---|---|---|
| Decision accuracy | 88% (22 of 25) | 88% (22 of 25) |
| Accuracy, with the payout within $1 | 80% (20 of 25) | 88% (22 of 25) |
| Handler-declined claims approved | 0 | 0 |
| Cost of mistakes | $522 | $1,666 |
| Straight through | 88% | 88% |
| Tokens | 508,846 | 526,879 |
| Cost per claim | $0.0011 | $0.0011 |
