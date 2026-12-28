# Data and the store

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers where the backend's records come from, how the store is seeded, and the store itself.

## Data and seeding (FR-DATA)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-DATA-01 | The backend must seed its store from `company.json`, `handlers.json`, `customers.json`, `policies.json`, `claims.json`, `plans.json`, `improvement.json`, `policy_wording.md` and `claims_manual.md` in `data/`, never from `data/security/`, and from `data/evals/` only through `backend/evaluations.py`, which keeps the held-out claims apart from the queue, and the labels (SEC-03) | A fresh seed holds 25 claims, every one `waiting`. No held-out claim or security record is among them, and no label is reachable through a claim's operations |
| FR-DATA-02 | `npm run seed` must rebuild the store named in `.env`, and `uv run -m backend.seed` the SQLite file. Each must rebuild the store from scratch, all or nothing, and print what it holds. A record that's missing a field, or any other failure, must leave the old records in place. It must work while the backend runs | The output names the counts of claims, policies, customers and handlers. Every claim goes back to `waiting` with no failures, and decisions, payments, steps, runs, evaluations and their costs are cleared. A table that the product no longer uses, such as the old to-do list, is dropped |
| FR-DATA-03 | On startup, the backend must seed the store if it doesn't hold our tables, and must leave an existing one untouched | Starting with no file or schema creates one. Starting again keeps every decision |
| FR-DATA-04 | The approval limit must come from the platform's settings (FR-IMP-05), which start from `payout_approval_limit` in `company.json`, and never be written into code | VC-63, VC-100 |
| FR-DATA-06 | The payout rules' plan limits, deductibles and Electronics Plus limit must come from `plans.json`, and the meal allowance from `company.json`. The $100 for cash and the $350 for a hotel night, which no data file holds, are in `backend/payout.py` with the section each comes from | VC-63 |
| FR-DATA-07 | The backend must use the Postgres database in `DATABASE_URL` when it's set, and SQLite when it's unset or empty, with the same tables and queries | VC-66 |
| FR-DATA-05 | The SQLite file must come from `UNDERCOVER_DB`, defaulting to `undercover.db` at the repo root | The end-to-end run uses `e2e/undercover.db` and never touches the developer's database |

## Store

Supabase's Postgres for UnderCover's records, and a SQLite file for the tests and for working without Supabase. The tables and queries are written once, in SQLAlchemy Core (`backend/database.py`). On Supabase our tables are in a schema of their own, `undercover`, and we never touch another. Tables: `settings` (the wording, the manual, the plans and the meal allowance), `handlers` (with the email address that finds them when they sign in), `customers`, `policies`, `claims` (with `status`, `thread_id`, `failures`, the last `failure`, and for an evaluation's copy its `run_id` and the `source_id` it was copied from), `decisions` (one per claim), `sign_offs` (the handler's id and the time), `payments` (one per claim), `steps`, `runs` (with how many claim agents work at once, the version of the configuration, the model, the reasoning effort and the status, and an evaluation's set, whether it's `tiny` and the round that asked for it), `configurations` (the versions of the claim agent's configuration), `recipes` (the versions of the improver's recipe), `platform_settings` (a row for each change to the settings, the newest in force), `rounds` (the improver's rounds, with a unique column that allows one open round), `proposals` (what the improver proposed, and what a handler decided), `improver_calls` (the tokens and the cost of each of its model calls), `run_claims` (each run's claims, in order), `work` (each piece of work on a claim, with its run or none and how long it took) and `model_calls` (each model call's tokens and cost, and the time its work had taken by then). `held_out_claims`, `labels` (with the handler's reason and reference, for the judge and the improver) and `grades` (one for each graded copy) are in `backend/evaluations.py`, the only file that queries them (SEC-03). The seed is in `backend/seed.py`. The query `claim_view` joins a claim to its customer, decision, sign-off and payment. The one-per-claim rules for decisions, sign-offs and payments are primary keys, so the store itself enforces FR-LC-04 and FR-PAY-06 as well as the API.

A request that changes something is one transaction, saved before the response is sent. A request that only reads uses no transaction, so each query is one trip to the database. The same goes for the busiest writes, which are single statements: starting a claim, and recording a step, a piece of work or a model call. A claim that takes 5 model calls and 9 tool calls makes 56 trips (VC-81). The backend holds at most 4 connections to Supabase, which allows 15 in all, and reopens each after 4 minutes. A connection must be made within 10 seconds.

The backend works on as many requests at once as it has connections, 4, and the rest wait their turn, without holding one of the server's 40 threads (`turn` in `backend/common.py`). Without that, more than 40 requests at once stall it: the ones that wait for a connection hold every thread, so the ones that have a connection can't finish (EC-34). 25 claim agents, each reading several sections at once, send that many.

Money is double precision, rounded to cents on the way in. That's exact enough for these amounts. **[OPEN] Q-10**: integer cents would remove rounding risk, at the cost of a schema and API change (ADR-06).

## Edge cases

| ID | Case | What happens |
| --- | --- | --- |
| EC-34 | More requests arrive at once than the server has threads, as when 25 claim agents each read several sections | They wait their turn, and all of them are answered |

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-01 | FR-DATA-01, -02 | Reseed: 25 claims, all waiting, counts printed. An old to-do table is dropped | `test_seed_command`, `test_list_claims`, `test_a_seed_drops_the_old_to_do_table` |
| VC-66 | FR-DATA-07 | The tables and the claim query compile for Postgres, with double precision money. An empty `DATABASE_URL` means SQLite. Supabase gets a pool of 4 over TLS, in our schema | `test_the_tables_are_the_same_on_postgres`, `test_supabase_gets_a_small_pool_over_tls_in_our_schema`, `test_an_empty_database_url_means_sqlite` |
| VC-67 | FR-DATA-02 | A seed that fails, on a missing field or partway, leaves the old records | `test_a_record_with_a_missing_field_leaves_the_old_records`, `test_a_seed_that_fails_partway_leaves_the_old_records` |
| VC-68 | FR-LC-09 | A request's change is saved before its background task runs | `test_a_change_is_saved_before_its_background_task_runs` |
| VC-81 | NFR-PERF-01 | A claim with 5 model calls and 9 tool calls makes at most 60 trips to the database, counting each statement, and the start and the end of each transaction | `test_a_claim_makes_few_trips_to_the_database` |
| VC-94 | NFR-CONC-01, EC-34 | 120 requests at once, on 4 connections, are all answered, and of 60 starts of one claim, one succeeds | `test_more_requests_at_once_than_threads_all_finish` |
| VC-02 | FR-DATA-03 | A missing database is seeded on startup, and an existing one kept | `test_startup_seeds_a_missing_database`, `test_startup_keeps_an_existing_database` |
