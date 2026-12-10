# Specification: the UnderCover claims platform

| | |
| --- | --- |
| What it describes | The whole product as it stands: the backend, the UnderCover Agent, the dashboard and scoring, running on one developer machine |
| As of | December 10, 2026, branch `manish-harness`, built on commit `b543936` |
| Status | **Approved by the forward deployed engineer on December 10, 2026.** Rewritten that day to describe the product as built, after change `manish-mvp`. The head of claims operations hasn't yet confirmed the scope or the accuracy targets (`specs/governance.md`) |
| Owner | The forward deployed engineer, with the head of claims operations for scope, business rules and accuracy targets |
| Companion documents | `TECH_STACK.md`, `CODE_STANDARDS.md`, `PROCESS.md`, `BRAND.md`, `REVIEW.md`, `STATUS.md`, `architecture/high-level-architecture.md`, `data/README.md` |

## How to read this document

This specification is the authority on what the product is and must do: this file, which summarizes the product and indexes it, and the area files in `docs/specs/`, which hold the detail. It describes the product as built. Where the code does something the specification doesn't describe, that's a finding for review (`REVIEW.md`, R-SCOPE-06).

Each requirement has a stable ID that never gets reused. IDs are grouped by area: `BN-` for business needs, `FR-` for functional, `NFR-` for non-functional, `SEC-` for security and privacy, `OBS-` for observability, `OPS-` for operations, `ADR-` for decisions, `VC-` for verification cases and `Q-` for open questions. "Must" is a requirement. "Should" is a proposal.

Four labels mark everything that isn't settled:

- **[ASSUMPTION]**: something this spec assumes, which needs confirming.
- **[PROPOSED]**: a threshold or behavior this spec suggests. It is not a requirement until it's approved.
- **[OPEN]**: a decision that belongs to UnderCover and hasn't been made. These are listed together in `specs/governance.md`.
- **[GAP]**: a place where the product doesn't yet meet a requirement as written.

Nothing here sets an enterprise policy or records an approval that wasn't given.

### How the specification changes

Each change to the product has its own folder, `docs/changes/<branch name>/`, with:

- `intent.md`: what the change is for, from whoever at UnderCover asked for it.
- `plan.md`: how the change is built, with its decisions, approved by the forward deployed engineer before any code is written.

A change updates this file and the area files it affects to describe the product with that change built, in the same branch. The change folders keep the history. The specification describes only the present.

| Change | Folder | What it did |
| --- | --- | --- |
| `manish-mvp` | `docs/changes/manish-mvp/` | The claims pilot: the backend, the dashboard and the first agent, then the specification's gaps closed: concurrent requests, scoring, the turn limit, the tools bound to their claim, returning a stuck claim, and the runbook |

---

## 1. The problem and the product

### 1.1 The problem

UnderCover Travel Insurance sells travel insurance on three plans: Economy, Premium and First. Three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and the policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information.

Handling every claim by hand is slow, and the queue's throughput is limited to what three people can read.

### 1.2 What the product does

The UnderCover Agent works the queue the way a handler does. For each claim, it reads the claim, the customer's policy and claim history, and the policy wording. It approves, declines or refers the claim, works out the payout when it approves, and explains the decision in two or three sentences with the relevant section of the policy wording. The goal is to handle claims straight through, as accurately as the handlers do.

Handlers watch the agent's work in a dashboard and sign off every payout over $1,000 before it's paid. The handlers' own decisions on the same claims are used to score the agent, which never sees them.

### 1.3 Business needs

| ID | Need |
| --- | --- |
| BN-01 | Three plans: Economy, Premium and First |
| BN-02 | The agent works the queue the way a handler does |
| BN-03 | It reads the claim and the customer's policy and claim history, and looks up the sections of the policy wording and the claims manual it needs, the way a handler would |
| BN-04 | It approves, declines or refers the claim |
| BN-05 | It works out the payout when it approves |
| BN-06 | It explains the decision in two or three sentences, with the relevant section of the policy |
| BN-07 | Claims are handled straight through, as accurately as the handlers |
| BN-08 | The queue shows each claim's state: waiting, in progress, waiting for sign-off or decided |
| BN-09 | Each claim can be seen in full, with the agent's decision and its reasons |
| BN-10 | The agent's work on a claim can be watched step by step while it works |
| BN-11 | The agent's instructions can be read, but not changed |
| BN-12 | A payout over $1,000 needs a handler's sign-off. The agent can approve such a claim, but the system blocks the payment until a handler signs off, even if the agent tries to pay |
| BN-13 | Decisions follow the claims manual as well as the policy wording |
| BN-14 | The handlers' decisions in `data/evals/` check the agent's work, and the agent never sees them |
| BN-15 | Amounts are in US dollars |
| BN-16 | The records come from `data/`, and the held-out claims in `data/evals/` stay out of the queue |

These replace the `INT-` statements of earlier versions, with the same numbers.

### 1.4 Users

| User | What they do |
| --- | --- |
| Claims handler | Watches the queue and the agent's work, reads the instructions, and signs off payouts over the limit. There are three, in `data/handlers.json` |
| Operator | Seeds the store, runs the agent and scoring, and returns a stuck claim. In the pilot, the forward deployed engineer |
| Head of claims operations | The business owner: approves scope, business rules and accuracy targets |

### 1.5 Scope

In scope:

- A backend that holds the queue, the policies, the customers' claim history, the handlers and the policy wording, seeded from `data/`.
- The claim lifecycle, recorded decisions, simulated payments, the sign-off hold for payouts over the limit, and returning a stuck claim to the queue.
- The UnderCover Agent, run from the command line, on one claim or on every waiting claim.
- A dashboard for the queue, each claim in full, the agent's steps as they happen, sign-off, and the agent's instructions, read only.
- Scoring of the agent's decisions against the handlers' decisions in `data/evals/`, without the agent ever seeing them.

Out of scope:

| ID | Excluded |
| --- | --- |
| OOS-02 | Sign-in. Everyone who uses the screens sees everything |
| OOS-03 | Real payments |
| OOS-04 | Messages to customers |
| OOS-05 | Starting the agent from the dashboard |
| OOS-06 | Deploying anywhere but a developer's machine |

### 1.6 Traceability matrix

| Need | Requirements | Verification |
| --- | --- | --- |
| BN-01, BN-15 | FR-DATA-01, FR-DATA-04, FR-AGT-11 | VC-01, VC-30 |
| BN-02 | FR-AGT-01, FR-AGT-08, FR-AGT-12, FR-AGT-15 to FR-AGT-23, FR-LC-01 to FR-LC-03, FR-LC-08, FR-LC-10 to FR-LC-12 | VC-20 to VC-25, VC-27, VC-28, VC-34 to VC-38 |
| BN-03 | FR-AGT-02, FR-AGT-03, FR-AGT-04, FR-AGT-10, FR-AGT-13 | VC-20, VC-21, VC-33, VC-52, VC-55 |
| BN-04, BN-05 | FR-LC-04 to FR-LC-06, FR-LC-09, FR-AGT-06 | VC-10 to VC-13, VC-19 |
| BN-06 | FR-AGT-06, FR-AGT-07 | VC-12, VC-31 |
| BN-07 | FR-EVAL-01 to FR-EVAL-06, NFR-QUAL-01 | VC-30 to VC-32 |
| BN-08 | FR-UI-01, FR-UI-06, FR-UI-09 | VC-40, VC-44, VC-49 |
| BN-09 | FR-UI-02, FR-UI-10 | VC-41, VC-47, VC-48 |
| BN-10 | FR-UI-03, FR-AGT-05 | VC-42, VC-22 |
| BN-11 | FR-UI-05, SEC-08 | VC-43 |
| BN-12 | FR-PAY-01 to FR-PAY-06, SEC-01, SEC-02 | VC-14 to VC-18, VC-50, VC-51 |
| BN-13 | FR-AGT-10 | VC-30, VC-31, VC-33 |
| BN-14 | SEC-03, SEC-04, FR-EVAL-02 | VC-53, VC-54 |
| BN-16 | FR-DATA-01, FR-DATA-02, FR-EVAL-06 | VC-01, VC-02, VC-32, VC-53 |
| OOS-02 to OOS-04 | FR-PAY-06 | VC-14 |

The requirement and verification IDs are defined in the area files in section 2.

---

## 2. Index of the area files

The detail lives in one file per product area, in `docs/specs/`. Read this file first, then only the area files a change touches.

| File | Area | What it covers | IDs |
| --- | --- | --- | --- |
| [`specs/claims.md`](specs/claims.md) | Claims: lifecycle, payment and sign-off | The claim's states, deciding, paying, signing off, failing and returning a claim | FR-LC, FR-PAY, W-07, EC-01 to EC-05, EC-07 to EC-10, EC-19, EC-20, VC-10 to VC-19, VC-28, VC-29, VC-62 |
| [`specs/agent.md`](specs/agent.md) | The UnderCover Agent | The queue agent that runs the queue and keeps its to-do list, the claim agent that reads, decides and pays a claim and looks up the wording and the manual, failures, retries and the cap, and the command | FR-AGT, W-01, W-02, EC-06, EC-12 to EC-15, EC-17, EC-18, EC-21 to EC-25, VC-20 to VC-27, VC-33 to VC-38 |
| [`specs/dashboard.md`](specs/dashboard.md) | Dashboard | The queue and the current run, a claim and what the agent read, sign-off and the instructions on screen | FR-UI, W-03 to W-06, VC-40 to VC-49 |
| [`specs/scoring.md`](specs/scoring.md) | Scoring | Scoring against the handlers' decisions, and the held-out store | FR-EVAL, W-06, EC-16, VC-30 to VC-32 |
| [`specs/data.md`](specs/data.md) | Data and the store | Seeding from `data/`, and the SQLite store | FR-DATA, VC-01, VC-02 |
| [`specs/api.md`](specs/api.md) | API and data contracts | The API's rules, operations, status codes and data shapes | API-R, EC-11, VC-03, VC-04, VC-61 |
| [`specs/security.md`](specs/security.md) | Security and privacy | Payment controls, the answer key's isolation, the agent's limits, privacy | SEC, NEG, VC-50 to VC-58 |
| [`specs/quality.md`](specs/quality.md) | Quality | Non-functional requirements, verification levels and acceptance criteria | NFR, VC-60, acceptance criteria |
| [`specs/operations.md`](specs/operations.md) | Operations | Failure handling, observability, deployment and running the product | F, OBS, OPS |
| [`specs/architecture.md`](specs/architecture.md) | Architecture and decisions | Components, principles, integrations, standards and decisions | AP, INTG, ADR |
| [`specs/governance.md`](specs/governance.md) | Governance | Assumptions, approvals and open questions | A, Q, approvals |
