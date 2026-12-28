# Specification: the UnderCover claims platform

| | |
| --- | --- |
| What it describes | The whole product as it stands: the backend, the UnderCover Agent, the dashboard and scoring, running on one developer machine |
| As of | December 28, 2026, branch `manish-improve`, with that change built |
| Status | **Approved by the forward deployed engineer on December 10, 2026.** Rewritten that day to describe the product as built, after change `manish-mvp`, then updated by changes `manish-harness`, `manish-durable`, `manish-swarm` and `manish-improve` under their approved plans. The head of claims operations hasn't yet confirmed the scope or the accuracy targets (`specs/governance.md`) |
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
| `manish-durable` | `docs/changes/manish-durable/` | The payout rules in the backend, with a payout tool for the claim agent, tracing in Langfuse, the records on Supabase, a claim agent that carries on after a stop, and a sign-off that the agent picks up to pay |
| `manish-improve` | `docs/changes/manish-improve/` | Built, and not yet approved by a review: handlers sign in, the claim agent's configuration in versions, a judge for its explanations, an improver that proposes changes for a handler to approve, and a Settings page |
| `manish-swarm` | `docs/changes/manish-swarm/` | Working the queue at speed and seeing how well it goes: a dispatcher with no model and up to 25 claim agents at once in place of the queue agent, the cost and time of every claim, and evaluations on copies of our labelled claims, compared on a scoreboard, with GPT-6 Luna as the default model |
| `manish-harness` | `docs/changes/manish-harness/` | Getting ready for harder claims: one run works the queue with a queue agent and a to-do list, a fresh claim agent for each claim, the claims manual and the wording looked up a section at a time, failed claims retried or left for a handler, a cap for trials, and DeepSeek V4.1 Flash as the default model |

---

## 1. The problem and the product

### 1.1 The problem

UnderCover Travel Insurance sells travel insurance on three plans: Economy, Premium and First. Three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and the policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information.

Handling every claim by hand is slow, and the queue's throughput is limited to what three people can read.

### 1.2 What the product does

The UnderCover Agent works each claim the way a handler does. A handler starts a dispatch, which works the whole queue, oldest claim first, with up to 25 claim agents working at once, each on a claim of its own. For each claim, the claim agent reads the claim and the customer's policy and claim history, and looks up the sections of the policy wording and the claims manual it needs. It saves its progress after every step, so a claim whose work was stopped carries on from there. It approves, declines or refers the claim, works out the payout when it approves, and explains the decision in two or three sentences with the relevant section of the policy wording. The goal is to handle claims straight through, as accurately as the handlers do.

Problems are put right without anyone stepping in: a claim that fails before it's decided goes back in the queue and is tried once more, and a claim that fails twice is left for a handler. A claim that hits a rate limit or a timeout waits and carries on.

Handlers sign in to a dashboard with their email address and password. They watch the dispatch's claims, with what each cost and how long it took, and the agent's work on each claim, including what it read. A handler who may sign off payouts over the approval limit signs off each one before it's paid. The agent then pays it. The handlers' own decisions on the same claims, and on 25 more that are held out of the queue, are used to score the agent, which never sees them. An evaluation works copies of them, so the queue isn't touched, a judge grades how well the agent explained each decision, and a scoreboard compares the evaluations.

An improver, a second agent, proposes changes to the claim agent's instructions, model or reasoning effort, one in each round. A handler who may sign off payouts over the approval limit starts a round, and approves or rejects what it proposes. An approved change is evaluated, and our rule keeps it only if it does better on the 25 held-out claims, whose answers the improver never sees. It may also propose a better recipe for its own work.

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
| BN-08 | The queue shows each claim's state: waiting, in progress, waiting for sign-off, decided or left for a handler |
| BN-09 | Each claim can be seen in full, with the agent's decision and its reasons |
| BN-10 | The agent's work on a claim can be watched step by step while it works |
| BN-11 | The claim agent's instructions, model and reasoning effort can be read, and nobody edits them directly. They change only in a new version (BN-33), from a proposal that a handler approved (BN-36). They're written from the policy wording and the manual, and never name a claim |
| BN-12 | A payout over the approval limit, $1,000 to start with, needs a handler's sign-off. The agent can approve such a claim, but the system blocks the payment until a handler signs off, even if the agent tries to pay |
| BN-13 | Decisions follow the claims manual as well as the policy wording |
| BN-14 | The handlers' decisions in `data/evals/` check the agent's work, and the claim agent never sees them. The backend holds them to score evaluations, apart from everything the claim agent and the claim pages use. The improver reads the evaluation set's, and only average scores from the held-out set |
| BN-15 | Amounts are in US dollars |
| BN-16 | The records come from `data/`, and the held-out claims in `data/evals/` stay out of the queue. Only an evaluation works them, as copies |
| BN-17 | One dispatch works the whole queue, oldest submitted first, with up to N claims worked at once, N being from 1 to 25. Code chooses the claims, with no model. It finishes with a short summary for the handlers, built from the records. The agent can still be run on one named claim |
| BN-18 | The queue page shows each of the latest dispatch's claims and where it stands, with the dispatch's model cost and time |
| BN-19 | Each claim is worked by a claim agent of its own, which is reported in one line. Every step on a claim is recorded on that claim |
| BN-20 | The claim page shows the sections of the wording and the manual the agent read |
| BN-21 | One bad claim never stops a dispatch or leaves a claim stuck in progress. A claim that fails before it's decided goes back in the queue and the same dispatch tries it once more, and a claim that fails twice is left for a handler. A claim that hits a rate limit or a timeout waits and carries on as the same attempt, and stays in progress for the next dispatch if that goes on. No claim is decided or paid twice |
| BN-22 | The first version of the claim agent uses GPT-6 Luna with low reasoning effort. `MODEL_NAME` overrides every version's model |
| BN-29 | The cost and the time of the agent's work are recorded for every claim |
| BN-30 | A handler starts a dispatch on the queue page, choosing how many claims are worked at once. Only one run goes at a time, and a start that's refused, or that finds the agent's service down, says so |
| BN-31 | A handler can evaluate the agent on either labelled set of claims, or its tiny five, without touching the queue. A scoreboard compares the evaluations on accuracy, the cost of mistakes, the straight-through rate, cost and time, and shows each claim's decision beside the handler's |
| BN-32 | Our handlers sign in to the dashboard with their email address and password. The backend checks who they are on every action a handler takes, and a sign-off records the signed-in handler. Only a handler who can sign off payouts over the limit may do that, and the page tells anyone else why they can't |
| BN-33 | What the claim agent works from, its instructions, model and reasoning effort, is one configuration kept in versions. Each version records what it changed, why, who approved it and when, and each dispatch and evaluation records the version it used |
| BN-34 | Our handlers can see the platform's settings: the approval limit, and the limits the improver works to. A handler who can sign off payouts over the limit can change them, and each change records who made it and when. The models the claim agent may use are listed there and set in a file. Each browser remembers its own appearance |
| BN-35 | An evaluation also grades how well the agent explains its decisions, against the handlers' reasons. The scoreboard shows the average grade, and an evaluation shows each claim's grade, and whether the agent gave the same grounds and the same section |
| BN-36 | An improver proposes changes to the claim agent in rounds, one change a round, and may propose a better recipe for itself. Nothing changes until a handler who can sign off payouts over the limit approves it. Each new version is evaluated on both labelled sets, and our rule keeps it only if it does better on the held-out claims without getting worse. A handler can stop a round at any time, and a round never costs much more than its limit |
| BN-23 | The payout rules are part of our systems, and the claim agent works out payouts with them |
| BN-24 | Everything the agent does on one claim is traced and easy to find together, including work that carries on after a pause |
| BN-25 | UnderCover's records are on Supabase, in a schema of their own, and the checks need no Supabase |
| BN-26 | Work survives a restart: a claim or a dispatch that was stopped is finished by the next dispatch, from where it was |
| BN-27 | Nothing happens twice: a claim is decided once and paid once, whatever is repeated |
| BN-28 | When a handler signs off, the agent picks the claim back up by itself and pays it, and the claim shows who signed off and when |

These replace the `INT-` statements of earlier versions, with the same numbers.

### 1.4 Users

| User | What they do |
| --- | --- |
| Claims handler | Starts dispatches and evaluations, compares the scores, watches the queue and the agent's work, reads the agent's configuration, and signs off payouts over the limit. There are three, in `data/handlers.json`. Dana Whitfield can sign off payouts over the limit, change the platform's settings, start and stop improvement rounds, and approve or reject what the improver proposes. Marcus Oyelaran and Priya Raman can't |
| Operator | Seeds the store, runs the agent on one claim, runs scoring and evaluations, and returns a stuck claim. In the pilot, the forward deployed engineer |
| Head of claims operations | The business owner: approves scope, business rules and accuracy targets |

### 1.5 Scope

In scope:

- A backend that holds the queue, the policies, the customers' claim history, the handlers, the policy wording and the claims manual, seeded from `data/`, with the wording and the manual served a section at a time, and each dispatch with its claims, their cost and their time.
- The claim lifecycle, recorded decisions, simulated payments, the sign-off hold for payouts over the limit, failed claims counted, retried or left for a handler, and returning a stuck claim to the queue.
- The UnderCover Agent: a dispatcher that works the queue with up to 25 claim agents at once, started on the dashboard, or a claim agent on one named claim, from the command line.
- Sign-in for our handlers, through Supabase Auth, with no sign-up. The backend checks the handler on every action a handler takes.
- A dashboard for the queue and the latest dispatch, each claim in full, the agent's steps and the sections it read as they happen, sign-off, the start of a dispatch, the scoreboard with each evaluation's claims, the versions of the claim agent's configuration, the improver's rounds and their proposals, and the platform's settings.
- The claim agent's instructions, model and reasoning effort in versions, and the platform's settings with their history.
- The improver, which proposes changes to the claim agent in rounds, with a handler's approval, a spending limit and our rule on what's kept.
- Scoring of the agent's decisions against the handlers' decisions in `data/evals/`, on the queue or in an evaluation on copies of either labelled set, without the agent ever seeing them.

Out of scope:

| ID | Excluded |
| --- | --- |
| OOS-03 | Real payments |
| OOS-04 | Messages to customers |
| OOS-06 | Deploying anywhere but a developer's machine |

### 1.6 Traceability matrix

| Need | Requirements | Verification |
| --- | --- | --- |
| BN-01, BN-15 | FR-DATA-01, FR-DATA-04, FR-AGT-11 | VC-01, VC-30 |
| BN-02 | FR-AGT-01, FR-AGT-08, FR-AGT-12, FR-AGT-15, FR-AGT-16, FR-AGT-19, FR-AGT-22, FR-AGT-23, FR-LC-01 to FR-LC-03, FR-LC-08, FR-LC-10 to FR-LC-12 | VC-20 to VC-25, VC-27, VC-28, VC-34, VC-36 |
| BN-03 | FR-AGT-02, FR-AGT-03, FR-AGT-04, FR-AGT-10, FR-AGT-13 | VC-20, VC-21, VC-33, VC-52, VC-55 |
| BN-04, BN-05 | FR-LC-04 to FR-LC-06, FR-LC-09, FR-AGT-06 | VC-10 to VC-13, VC-19 |
| BN-06 | FR-AGT-06, FR-AGT-07 | VC-12, VC-31 |
| BN-07 | FR-EVAL-01 to FR-EVAL-05, FR-EVAL-07, FR-EVAL-10, NFR-QUAL-01 | VC-30, VC-31, VC-87 |
| BN-31 | FR-EVAL-08 to FR-EVAL-12, FR-LC-13, FR-AGT-32, FR-UI-12 to FR-UI-14, W-10, W-11 | VC-87, VC-88, VC-90 to VC-93 |
| BN-08 | FR-UI-01, FR-UI-06, FR-UI-07, FR-UI-09, FR-UI-21, FR-LC-01 | VC-40, VC-44, VC-49, VC-112 |
| BN-09 | FR-UI-02, FR-UI-10 | VC-41, VC-47, VC-48 |
| BN-10 | FR-UI-03, FR-AGT-05 | VC-42, VC-22 |
| BN-11 | FR-UI-05, FR-AGT-03, FR-IMP-01, SEC-08 | VC-43, VC-55 |
| BN-12 | FR-PAY-01 to FR-PAY-06, FR-DATA-04, FR-IMP-05, SEC-01, SEC-02 | VC-14 to VC-18, VC-50, VC-51, VC-100 |
| BN-13 | FR-AGT-10 | VC-30, VC-31, VC-33 |
| BN-14 | SEC-03, SEC-04, FR-EVAL-02, FR-EVAL-05, FR-IMP-14 | VC-53, VC-54, VC-89, VC-95, VC-106, VC-109 |
| BN-16 | FR-DATA-01, FR-DATA-02, FR-EVAL-09 | VC-01, VC-02, VC-53, VC-87 |
| BN-17 | FR-AGT-08, FR-AGT-22, FR-AGT-23, FR-AGT-32, W-01, W-02 | VC-24, VC-61, VC-82, VC-84, VC-94, VC-96 |
| BN-18 | FR-UI-09, W-08 | VC-49, VC-61 |
| BN-30 | FR-UI-11, FR-AGT-29, FR-AGT-32, W-09 | VC-84 to VC-86 |
| BN-19 | FR-AGT-01, FR-AGT-05, FR-AGT-13, FR-AGT-15 | VC-20, VC-22, VC-34, VC-52 |
| BN-20 | FR-AGT-05, FR-AGT-10, FR-UI-03, FR-UI-10 | VC-33, VC-47 |
| BN-21 | FR-AGT-08, FR-AGT-12, FR-AGT-14, FR-AGT-15, FR-AGT-19, FR-AGT-31, FR-LC-09 to FR-LC-12 | VC-19, VC-25, VC-27, VC-29, VC-34, VC-36, VC-62, VC-77, VC-83 |
| BN-22 | FR-AGT-09, FR-IMP-01, FR-IMP-06 | VC-26, VC-99 |
| BN-29 | FR-AGT-30, OBS-04 | VC-79 to VC-81 |
| BN-23 | FR-PAY-07, FR-AGT-24, FR-DATA-06 | VC-63, VC-64 |
| BN-24 | OBS-07 | VC-65, VC-76 |
| BN-25 | FR-DATA-02, FR-DATA-07 | VC-66, VC-67 |
| BN-26 | FR-AGT-25 to FR-AGT-27, FR-AGT-29, FR-LC-12 | VC-62, VC-69, VC-71, VC-78 |
| BN-27 | FR-LC-04, FR-LC-09, FR-PAY-06 | VC-14, VC-19, VC-69, VC-72 |
| BN-28 | FR-PAY-05, FR-PAY-08, FR-AGT-28, FR-UI-04 | VC-18, VC-45, VC-74, VC-75 |
| BN-32 | SEC-14, FR-UI-15, FR-PAY-05, W-12 | VC-51, VC-97, VC-98 |
| BN-33 | FR-IMP-01 to FR-IMP-04, FR-AGT-03, FR-UI-05, W-05 | VC-20, VC-43, VC-99 |
| BN-34 | FR-IMP-05, FR-IMP-06, FR-UI-16, FR-UI-17, SEC-15, W-13 | VC-100 to VC-102 |
| BN-35 | FR-IMP-07 to FR-IMP-10, FR-EVAL-10, FR-UI-12, FR-UI-13 | VC-87, VC-91, VC-92, VC-103 |
| BN-36 | FR-IMP-11 to FR-IMP-21, FR-UI-18 to FR-UI-20, SEC-16, OBS-08, W-14 | VC-97, VC-104 to VC-111 |
| OOS-03, OOS-04 | FR-PAY-06 | VC-14 |

The requirement and verification IDs are defined in the area files in section 2.

---

## 2. Index of the area files

The detail lives in one file per product area, in `docs/specs/`. Read this file first, then only the area files a change touches.

| File | Area | What it covers | IDs |
| --- | --- | --- | --- |
| [`specs/claims.md`](specs/claims.md) | Claims: lifecycle, payment and sign-off | The claim's states, working out a payout, deciding, paying, signing off, failing and returning a claim | FR-LC, FR-PAY, W-07, EC-01 to EC-05, EC-07 to EC-10, EC-19, EC-20, EC-35, VC-10 to VC-19, VC-28, VC-29, VC-62, VC-63, VC-72, VC-75 |
| [`specs/agent.md`](specs/agent.md) | The UnderCover Agent | The dispatcher that works the queue with up to 25 claim agents at once, the claim agent that reads, decides and pays a claim and looks up the wording and the manual, failures and retries, the service, and the command | FR-AGT, W-01, W-02, EC-06, EC-12 to EC-15, EC-17, EC-18, EC-21, EC-24, EC-26 to EC-30, EC-33, VC-20 to VC-27, VC-33, VC-34, VC-36, VC-64, VC-69, VC-71, VC-74, VC-76, VC-78, VC-79, VC-82 to VC-84 |
| [`specs/dashboard.md`](specs/dashboard.md) | Dashboard | Signing in, the queue and the latest dispatch, a claim and what the agent read, sign-off, the scoreboard, the agent's configuration, the improvement rounds and the settings on screen | FR-UI, W-03 to W-05, W-08, W-09, W-11 to W-13, VC-40 to VC-49, VC-86, VC-91 to VC-93, VC-98, VC-101, VC-102, VC-110 to VC-112 |
| [`specs/scoring.md`](specs/scoring.md) | Evaluations and scoring | Evaluations on copies of the labelled claims, their measures, and scoring the queue against the handlers' decisions | FR-EVAL, W-06, W-10, EC-16, EC-31, EC-32, VC-30, VC-31, VC-87, VC-88 |
| [`specs/improvement.md`](specs/improvement.md) | The agent's configuration and its improvement | The versions of the claim agent's configuration, the improver's recipe, the platform's settings, the models allowed, the judge, and the improver and its rounds | FR-IMP, W-14, EC-36 to EC-40, VC-99, VC-100, VC-103 to VC-108 |
| [`specs/data.md`](specs/data.md) | Data and the store | Seeding from `data/`, and the store on Supabase or SQLite | FR-DATA, EC-34, VC-01, VC-02, VC-66 to VC-68, VC-81, VC-94 |
| [`specs/api.md`](specs/api.md) | API and data contracts | The API's rules, operations, status codes and data shapes | API-R, EC-11, VC-03, VC-04, VC-61, VC-77, VC-80, VC-85, VC-90, VC-96 |
| [`specs/security.md`](specs/security.md) | Security and privacy | Sign-in, payment controls, the answer key's isolation, the agent's limits, privacy | SEC, NEG, VC-50 to VC-58, VC-73, VC-89, VC-95, VC-97, VC-109 |
| [`specs/quality.md`](specs/quality.md) | Quality | Non-functional requirements, verification levels and acceptance criteria | NFR, VC-60, acceptance criteria |
| [`specs/operations.md`](specs/operations.md) | Operations | Failure handling, observability, deployment and running the product | F, OBS, OPS, VC-65 |
| [`specs/architecture.md`](specs/architecture.md) | Architecture and decisions | Components, including the dispatcher and the claim agent, principles, integrations, standards and decisions | AP, INTG, ADR |
| [`specs/governance.md`](specs/governance.md) | Governance | Assumptions, approvals and open questions | A, Q, approvals |
