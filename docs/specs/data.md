# Data and the store

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers where the backend's records come from, how the store is seeded, and the store itself.

## Data and seeding (FR-DATA)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-DATA-01 | The backend must seed its store from `company.json`, `handlers.json`, `customers.json`, `policies.json`, `claims.json`, `plans.json`, `policy_wording.md` and `claims_manual.md` in `data/`, and never from `data/evals/` or `data/security/` | A fresh seed holds 25 claims, every one `waiting`. No eval or security record is reachable through the API |
| FR-DATA-02 | `uv run -m backend.seed` must rebuild the store from scratch and print what it holds | The output names the counts of claims, policies, customers and handlers. Every claim goes back to `waiting` with no failures, and decisions, payments, steps, runs and to-do lists are cleared |
| FR-DATA-03 | On startup, the backend must seed the store if the database file is missing, and must leave an existing one untouched | Starting with no file creates one. Starting again keeps every decision |
| FR-DATA-04 | The payout approval limit must come from `payout_approval_limit` in `company.json` and never be written into code | Changing the value and reseeding changes the point where payouts are held |
| FR-DATA-06 | The payout rules' plan limits, deductibles and Electronics Plus limit must come from `plans.json`, and the meal allowance from `company.json`. The $100 for cash and the $350 for a hotel night, which no data file holds, are in `backend/payout.py` with the section each comes from | VC-63 |
| FR-DATA-05 | The database location must come from `UNDERCOVER_DB`, defaulting to `undercover.db` at the repo root | The end-to-end run uses `e2e/undercover.db` and never touches the developer's database |

## Store

SQLite, one file. Tables: `settings` (the sign-off limit, the wording, the manual, the plans and the meal allowance), `handlers`, `customers`, `policies`, `claims` (with `status`, `thread_id`, `failures` and the last `failure`), `decisions` (one per claim), `payments` (one per claim), `steps`, `runs` (with the cap, the model, the status and the summary) and `todos` (each run's to-do list, in order). The view `claim_view` joins a claim to its customer, decision and payment. The one-per-claim rules for decisions and payments are primary keys, so the store itself enforces FR-LC-04 and FR-PAY-06 as well as the API.

Money is a SQLite REAL rounded to cents on the way in. That's exact enough for these amounts. **[OPEN] Q-10**: integer cents would remove rounding risk, at the cost of a schema and API change (ADR-06).

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-01 | FR-DATA-01, -02 | Reseed: 25 claims, all waiting, counts printed | `test_seed_command`, `test_list_claims` |
| VC-02 | FR-DATA-03 | A missing database is seeded on startup, and an existing one kept | `test_startup_seeds_a_missing_database`, `test_startup_keeps_an_existing_database` |
