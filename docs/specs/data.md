# Data and the store

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers where the backend's records come from, how the store is seeded, and the store itself.

## Data and seeding (FR-DATA)

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-DATA-01 | The backend must seed its store from `company.json`, `handlers.json`, `customers.json`, `policies.json`, `claims.json` and `policy_wording.md` in `data/`, and never from `data/evals/` or `data/security/` | A fresh seed holds 25 claims, every one `waiting`. No eval or security record is reachable through the API |
| FR-DATA-02 | `uv run -m backend.seed` must rebuild the store from scratch and print what it holds | The output names the counts of claims, policies, customers and handlers. Every claim goes back to `waiting`, and decisions, payments and steps are cleared |
| FR-DATA-03 | On startup, the backend must seed the store if the database file is missing, and must leave an existing one untouched | Starting with no file creates one. Starting again keeps every decision |
| FR-DATA-04 | The payout approval limit must come from `payout_approval_limit` in `company.json` and never be written into code | Changing the value and reseeding changes the point where payouts are held |
| FR-DATA-05 | The database location must come from `UNDERCOVER_DB`, defaulting to `undercover.db` at the repo root | The end-to-end run uses `e2e/undercover.db` and never touches the developer's database |

## Store

SQLite, one file. Tables: `settings` (the limit and the wording), `handlers`, `customers`, `policies`, `claims` (with `status` and `thread_id`), `decisions` (one per claim), `payments` (one per claim), `steps`. The view `claim_view` joins a claim to its customer, decision and payment. The one-per-claim rules for decisions and payments are primary keys, so the store itself enforces FR-LC-04 and FR-PAY-06 as well as the API.

Money is a SQLite REAL rounded to cents on the way in. That's exact enough for these amounts. **[OPEN] Q-10**: integer cents would remove rounding risk, at the cost of a schema and API change (ADR-06).

## Verification cases

| ID | Verifies | Case | Covered by |
| --- | --- | --- | --- |
| VC-01 | FR-DATA-01, -02 | Reseed: 25 claims, all waiting, counts printed | `test_seed_command`, `test_list_claims` |
| VC-02 | FR-DATA-03 | A missing database is seeded on startup, and an existing one kept | `test_startup_seeds_a_missing_database`, `test_startup_keeps_an_existing_database` |
