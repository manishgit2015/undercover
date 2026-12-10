# High-level architecture: the claims platform

| | |
| --- | --- |
| View | C4 level 2 (containers): the deployable processes, the stores and the external system, not classes or functions |
| As of | December 10, 2026, branch `manish-harness`, with that change built. First drawn on December 8, 2026 for the pilot |
| Sources | `docs/SPEC.md` and its area files in `docs/specs/` (the product as built, including the ADRs in `docs/specs/architecture.md`), `docs/changes/manish-harness/` (the current change's intent and its approved plan), `docs/TECH_STACK.md`, `docs/STATUS.md`, `AGENTS.md`, and the code in `backend/`, `agent/`, `scoring/`, `dashboard/`, with `playwright.config.ts` and `dashboard/vite.config.ts` |
| Scope | The product as built, running on one developer machine. Nothing is deployed (OOS-06) |
| Exports | [high-level-architecture.svg](high-level-architecture.svg) and [high-level-architecture.png](high-level-architecture.png), drawn from the Mermaid source below |

Every component in the diagram exists in the code. Nothing planned is drawn as built. The one item that's built but not yet allowed in use, the held-out store, is drawn dashed. Where the code and `docs/SPEC.md` disagree, section 10 records the difference rather than reconciling it.

## 1. Container diagram

```mermaid
flowchart LR
    handler(["Claims handler<br/>web browser"])
    operator(["Operator<br/>command line"])

    subgraph machine["Developer machine: localhost only, no sign-in"]
        dashboard["Dashboard<br/>React, Vite, TypeScript<br/>localhost:5173"]
        backend["Backend API<br/>FastAPI on uvicorn, 127.0.0.1:8000<br/>owns state and every rule<br/>runs, failures, sections"]
        instructions["Agent instructions<br/>backend/instructions/<br/>queue.md, claim.md"]
        db[("SQLite store<br/>undercover.db")]
        seed["Seed command<br/>uv run -m backend.seed"]
        records[("Business records<br/>data/: JSON, the wording, the manual")]

        subgraph agentzone["Agent process"]
            queueagent["Queue agent<br/>LangChain create_agent<br/>uv run -m agent [--cap N]<br/>to-do list, cap, retries, missed claims"]
            claimagent["Claim agent<br/>one per claim, from a clean start<br/>tools bound to its claim, 25-turn limit"]
            secrets["Secrets<br/>.env"]
        end

        subgraph evalzone["Evaluation zone: the only reader of data/evals/"]
            scoring["Scoring<br/>uv run -m scoring"]
            evals[("Answer key<br/>data/evals/")]
            heldout[("Held-out store<br/>scoring/held_out.db<br/>built, not yet served")]
        end
    end

    subgraph internet["External: internet"]
        openrouter["OpenRouter<br/>deepseek/deepseek-v4.1-flash"]
    end

    handler -->|"uses"| dashboard
    dashboard -->|"/api proxy: poll every 2 s, sign-off"| backend
    backend -->|"reads"| instructions
    backend -->|"SQL, one conditional update per state change"| db
    operator -->|"runs"| seed
    seed -->|"reads"| records
    seed -->|"rebuilds"| db
    operator -->|"POST return_claim"| backend
    operator -->|"runs the queue, capped for a trial"| queueagent
    operator -->|"runs on one claim"| claimagent
    secrets -->|"API key, model name"| queueagent
    secrets -->|"API key, model name"| claimagent
    queueagent -->|"work_claim: one claim, one line back"| claimagent
    queueagent -->|"HTTP JSON: claims, run, to-do list"| backend
    claimagent -->|"HTTP JSON: start, read, look up sections, decide, pay, steps, fail"| backend
    queueagent -->|"HTTPS chat API: the claim list and one-line reports"| openrouter
    claimagent -->|"HTTPS chat API: prompt with claim content"| openrouter
    operator -->|"runs"| scoring
    scoring -->|"HTTP GET: recorded decisions"| backend
    scoring -->|"reads labels"| evals
    scoring -->|"builds"| heldout

    classDef person fill:#073B4C,stroke:#073B4C,color:#FFFFFF
    classDef container fill:#FFFFFF,stroke:#073B4C,color:#073B4C
    classDef store fill:#E6FAF4,stroke:#073B4C,color:#073B4C
    classDef external fill:#118AB2,stroke:#118AB2,color:#FFFFFF
    classDef pending fill:#FFFFFF,stroke:#073B4C,color:#073B4C,stroke-dasharray:5 4
    class handler,operator person
    class dashboard,backend,instructions,seed,queueagent,claimagent,secrets,scoring container
    class db,records,evals store
    class heldout pending
    class openrouter external
    style machine fill:none,stroke:#EF476F,stroke-width:2px,stroke-dasharray:6 4
    style internet fill:none,stroke:#118AB2,stroke-width:2px,stroke-dasharray:6 4
    style evalzone fill:#FFF6E0,stroke:#C98A00,stroke-dasharray:6 4
    style agentzone fill:none,stroke:#073B4C,stroke-dasharray:3 3
```

**Legend**

| Notation | Meaning |
| --- | --- |
| Rounded, dark | A person |
| Rectangle | A process or file the pilot runs or reads: a container in C4 terms |
| Cylinder | A data store |
| Dashed cylinder | Built, but not yet allowed in use |
| Blue | An external system, outside UnderCover's ownership |
| Red dashed boundary | The trust boundary: the developer machine, reached only from localhost |
| Amber dashed boundary | The evaluation zone. Only scoring may read the answer key (SEC-03) |
| Thin dashed boundary | One process and what only it reads: the queue agent, the claim agents it runs, and their secrets |
| Solid arrow | A synchronous call or file read, labeled with what it carries |

The product has no asynchronous messaging: no broker, queue or event. Every interaction is a synchronous HTTP call, a SQL statement or a file read. The dashboard's live view polls on a timer (ADR-03), so the legend has no dashed arrow.

## 2. Components and responsibilities

| Component | Status | Responsibility | Technology | Where |
| --- | --- | --- | --- | --- |
| Claims handler | Person | Watches the queue and the agent's work, reads the instructions, signs off payouts over $1,000 | Web browser | `docs/SPEC.md` section 1.4 |
| Operator | Person | Seeds the store, starts runs of the agent, capped for a trial, runs scoring, returns a stuck claim. In the pilot, the forward deployed engineer | Command line | `docs/STATUS.md` |
| Dashboard | Existing | Three pages: the queue with the current run and its to-do list (`/`), a claim in full with its live steps, the sections the agent read, any failures and the sign-off form (`/claims/:claimId`), and the queue and claim instructions, read only (`/instructions`). No state of its own | React, Vite dev server, strict TypeScript | `dashboard/src/` |
| Backend API | Existing | The only owner of state and rules (ADR-01, AP-1): the claim lifecycle, the payment hold, sign-off, failures (ADR-14), runs and their to-do lists, serving the instructions, and the wording and the manual a section at a time (ADR-16). 21 operations, each with an operation id and a one-line docstring and no optional inputs | FastAPI on uvicorn, Pydantic, `sqlite3` | `backend/main.py`, `backend/models.py` |
| Agent instructions | Existing | What the queue agent and the claim agent are told, served together by `get_instructions`, with neither document in them. Read from disk on each request, never written through the API (AP-3, ADR-05, SEC-08) | Markdown | `backend/instructions/queue.md`, `backend/instructions/claim.md` |
| SQLite store | Existing | Settings (the limit, the wording and the manual), handlers, customers, policies, claims with their failures, decisions, payments, steps, and runs with their to-do lists, with the `claim_view` view. Primary keys allow one decision and one payment per claim | SQLite, one file, no ORM (ADR-02) | `backend/database.py`, path from `UNDERCOVER_DB` |
| Seed command | Existing | Rebuilds the store from `data/`, never from `data/evals/` or `data/security/`. The backend also seeds on startup when the file is missing | Python | `backend/seed.py` |
| Business records | Existing | The claims queue, policies, customers, plans, handlers, the payout limit, the policy wording and the claims manual | JSON and Markdown | `data/` |
| Queue agent | Existing | Runs the queue: starts a run, lists the claims, keeps the run's to-do list, and hands each claim to `work_claim`, which enforces the cap. Our code reminds it of missed claims, at most twice, and finishes the run with its summary (ADR-15). At most 20 model calls plus 5 for each place | LangChain `create_agent`, an in-memory checkpointer, `httpx` | `agent/main.py` (`work_queue`, `Queue`), `agent/tools.py` (`queue_tools`) |
| Claim agent | Existing | Works one claim from a clean start: starts it, fetches the claim instructions, looks up the sections it needs, decides, pays within the limit, and records every step. Its tools are bound to its claim (ADR-07 (a)), and it stops after 25 model turns. `work_claim` fails a claim it leaves undecided and reports the claim in one line from the backend's record (ADR-13) | LangChain `create_agent`, model-call limit and retry middleware, an in-memory checkpointer | `agent/main.py` (`run`, `work_claim`), `agent/tools.py` (`tools_for`) |
| Secrets | Existing | `OPENROUTER_API_KEY`, and `MODEL_NAME` optionally. Read by the agent only, and not in git | `.env`, through `python-dotenv` | `.env` |
| Scoring | Existing | Compares recorded decisions with the handlers', reported by difficulty against the targets. Also builds the held-out store and checks API latency. Kept outside the backend and the agent (ADR-09) | Python, `httpx` | `scoring/` |
| Answer key | Existing | The handlers' decisions and the held-out claims. Only scoring reads it | JSON | `data/evals/` |
| Held-out store | Built, not in use | A copy of the store with the held-out claims waiting and none of their decisions. Serving it to the agent waits for the engineer's SEC-03 clarification (plan decision D-03) | SQLite | `scoring/held_out.db`, ignored by git |
| OpenRouter | External | An OpenAI-compatible gateway to the model, `deepseek/deepseek-v4.1-flash` at low reasoning effort by default, with a 120-second timeout and two retries per call | HTTPS API | `https://openrouter.ai/api/v1` |

Not drawn because the pilot has none: an identity provider, an API gateway, a cache, a message broker, object storage, a monitoring stack, CI, and any cloud deployment. Each is either ruled out by the brief or belongs to a later build (section 8).

## 3. Key flows

**Running the queue** (W-01)

1. The operator runs `uv run -m agent`, or `uv run -m agent --cap 5` for a trial. `work_queue` counts the claims waiting or in progress and calls `start_run` with the cap, or that count, and the model. The backend marks any run still running as stopped and fails each claim it left in progress, counting one failure (FR-LC-12).
2. The queue agent gets the queue instructions and three tools: `list_claims`, `write_todos`, bound to the run, and `work_claim`. It lists the claims, writes its to-do list, and hands each waiting claim to `work_claim`, updating the list as it goes. The dashboard shows the list within one refresh.
3. `work_claim` refuses a claim the run hasn't started once the cap is reached. Otherwise it runs a claim agent, as below, and returns one line built from the backend's record, such as `CLM-1003  approve  $3,750.00  waiting for sign-off`, which is also printed. The queue agent never sees the claim's content (ADR-13).
4. When the queue agent ends, our code checks for missed claims and reminds it of any, at most twice (ADR-15). Then `finish_run` stores its final message as the summary, with any claim still missed named, and the summary is printed.

**Working a claim** (W-01, W-02)

1. `work_claim` runs a claim agent, from the queue or from `uv run -m agent CLM-1001`. It calls `start_claim` with a new thread id. The backend moves the claim from `waiting` to `in_progress` in one conditional update. A second start gets 409, and the claim is left as it is.
2. The claim agent fetches the `claim` instructions and builds a run with the tools bound to that claim: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `record_decision` and `pay_claim`.
3. Each model turn goes to OpenRouter with the claim instructions and the tool results so far, including the claim's story and documents and each section read. Each tool call is an HTTP request to the backend. The agent records every message, tool call and tool result with `record_step` as it happens, and each section it reads as a `read` step.
4. `record_decision` moves the claim to `decided`, or to `waiting_for_sign_off` when an approval is over the limit. `pay_claim` pays within the limit, or gets 403 for a held payout, which the agent treats as expected. `work_claim` pays an approval within the limit that the agent didn't pay.
5. If the claim agent raises, after the retries, or ends without a decision, `work_claim` calls `fail_claim`. The claim goes back to `waiting` with its failure counted and its steps kept, or to `left_for_handler` on its second failure (ADR-14). A claim that's decided is never retried.

**Watching and signing off** (W-03, W-04)

1. The dashboard asks the backend through Vite's `/api` proxy every 2 seconds, so a new step or state shows within one refresh.
2. On a held claim, the handler picks an allowed handler and signs off. `sign_off_claim` checks the handler's right to approve over the limit, records the payment and the handler's name, and moves the claim to `decided`.

**Scoring** (W-06)

1. After a live run, the operator runs `uv run -m scoring`. It reads the labels from `data/evals/` and fetches each claim's recorded decision through `get_claim`.
2. It prints a line per claim, totals by difficulty, and the headline over every claim, manual ones included, against the targets. A claim left for a handler counts as undecided. It exits 1 if a target is missed.
3. `uv run -m scoring build-held-out` writes the held-out store. Running the agent on it is the held-out path that waits for D-03.

**Reset and recovery**

- `uv run -m backend.seed` rebuilds the store from `data/` and clears every decision, payment and step.
- A failed claim goes back to `waiting` on its own, and the next run recovers a claim a stopped run left in progress. `return_claim` moves a claim stuck in progress back to `waiting` sooner, without counting a failure. Each keeps the claim's steps and clears its thread id, so a late step from the old attempt is refused. The runbook in `docs/STATUS.md` covers failure modes F-01 to F-05 and F-11 to F-13.

## 4. API and integration patterns

| ID | Integration | Pattern | Contract and failure handling |
| --- | --- | --- | --- |
| INTG-01 | Agents to backend | Synchronous REST over HTTP and JSON, to `http://localhost:8000`, 30-second timeout | A refused tool call goes back to the model as text ("Refused with status 403: ..."). A refused start leaves the claim as it is. A refused instructions fetch or step record fails the claim |
| INTG-02 | Agents to OpenRouter | Synchronous HTTPS, OpenAI-compatible chat API, 120-second timeout per call | A failed call is tried again twice. Then a claim agent's failure fails the claim and the run moves on (F-02), and a queue agent's failure finishes the run (F-11) |
| INTG-03 | Dashboard to backend | Same-origin `/api` requests, proxied by Vite to `UNDERCOVER_API`, or `http://127.0.0.1:8000` by default. Polls every 2 seconds | Errors show in the page, which keeps the last data shown |
| INTG-04 | Seed to `data/` | Files read at seed time only | A record missing a field leaves an empty store (F-09, an open gap) |
| INTG-05 | Scoring to `data/evals/` and the backend | Files read by scoring only, then HTTP GET to the backend | Read-only. Nothing from `data/evals/` enters the backend, the agent or the API |

API rules from `docs/TECH_STACK.md` and section 4 of the spec: every operation has an operation id, a one-line docstring and only required inputs (a test checks this). Paying is its own operation and takes the amount. Errors are `{"detail": "..."}` with 403, 404, 409 or 422, and a 500 is always a defect. Each tool is named after the operation it calls, which a test also checks. The dashboard's types in `dashboard/src/api.ts` are written by hand, and a test compares them with the backend's OpenAPI schemas.

## 5. Security and trust boundaries

| Boundary | What crosses it | Control |
| --- | --- | --- |
| TB-1: the developer machine | Nothing from outside. The backend listens on `127.0.0.1:8000` and the dashboard on `::1:5173` (SEC-11, checked in `docs/STATUS.md`) | Loopback binding only. The pilot assumes one machine (A-04) |
| TB-2: the model provider | The prompts: the instructions, the sections of the wording and the manual read, and each claim's story, documents and names. The queue agent's prompt holds the claim list, with customers' names, and the one-line reports. The API key goes in the request header | HTTPS. The key comes from `.env` and never appears in steps, responses or output (SEC-09, tested). Whether claim data may leave for a model provider is undecided (Q-13). It's acceptable with invented data |
| TB-3: the evaluation zone | Only scoring's own reads | Only `scoring/` reads `data/evals/`. Tests check that no backend or agent source mentions it, and that no API response or step carries eval-only text after a run (SEC-03, VC-53) |
| TB-4: untrusted claim content | Claim stories and documents, which may hold instructions to the AI (EC-12, `data/security/CLM-1901`) | The backend enforces the rules whatever the model does (AP-1, SEC-06): the payment hold, the exact payout, one decision. A test runs an agent that obeys the injection and shows it still can't pay |

**Authentication and authorization.** No one signs in (OOS-02). Anyone who reaches the dashboard can do everything it offers, including signing off as any allowed handler. The reviewer accepted this risk for the pilot (Q-05). Authorization is by rule, not by identity, and it lives in the backend:

- A held payout refuses every payment with 403, from any client and for any amount (SEC-01).
- Only `sign_off_claim`, by a handler whose record allows approving over the limit, moves a held claim to paid (SEC-02).
- Every state change is a single conditional update, so the loser of two requests at once gets 409.
- The agent's tools are bound to its claim. That's an agent-side control: the backend still accepts any client's request for any claim (ADR-07 (a), with (b) recommended once the agent runs remotely).
- No operation writes the instructions or the wording (SEC-08).

**Secrets.** There's one secret, `OPENROUTER_API_KEY`, in `.env` or the environment, read by the agent only. There's no secrets manager, which suits a single-machine pilot.

**Audit.** The store is the audit trail: each claim's thread id, steps, decision and payment, with times in UTC, and the name of the handler who signed off. uvicorn's access log prints each request. A reseed clears it all, and no retention rule is set (Q-13).

## 6. Data ownership and persistence

| Data | Owner | Written by | Read by | Lifetime |
| --- | --- | --- | --- | --- |
| Claims, policies, customers, handlers, settings | Backend | Seed only | Backend, which serves them through the API | Until the next reseed |
| Claim state, failures, decisions, payments, steps, runs and to-do lists | Backend | Backend operations only | Dashboard, agent and scoring, through the API | Until the next reseed. One decision and one payment per claim, enforced by primary keys |
| Agent instructions | Backend (a reviewed file) | Git commits only | Backend, on each `get_instructions` request | Versioned in git |
| Business records in `data/` | UnderCover | Not written by the pilot | Seed, and scoring for the wording's section titles | Versioned in git |
| Answer key in `data/evals/` | UnderCover | Not written by the pilot | Scoring only | Versioned in git |
| Held-out store | Scoring | `build-held-out` | The backend, once D-03 allows it | Rebuilt on demand, ignored by git |
| Agent run state | Agent process | LangGraph's in-memory checkpointer | The run itself | Lost when the process ends. The steps in the store are what's kept |
| Secrets | Operator | Operator | Agent | `.env`, outside git |

Money is a SQLite REAL rounded to cents (ADR-06). Switching to integer cents before any real money is recommended and not yet decided (Q-10).

## 7. Reliability and scalability

- **One process per component and one store file** (AP-5, ADR-02). One agent runs at a time against one backend (NFR-CONC-01). The dashboard and scoring are read-mostly clients.
- **Concurrent requests are safe** for the pilot's one backend. Each state change is one conditional SQL update, and a lost race returns 409 rather than a 500 or a double start. Tests cover two starts, decisions, payments and sign-offs at once.
- **Bounded runs.** A claim agent stops after 25 model turns, and the queue agent after 20 plus 5 for each place. Each model call times out after 120 seconds and is tried again twice, and each backend request times out after 30 seconds. A run is capped, at the number waiting when it starts unless `--cap` says fewer.
- **Failures put right.** A claim that fails goes back in the queue with its steps and is retried later in the run, without taking a new place. Its second failure leaves it for a handler. Failures are counted in the backend, so they survive the agent's process (ADR-14).
- **Measured on December 8, 2026:** API reads had a p95 of 1.7 ms, against a 200 ms target (NFR-PERF-02). The live run of 25 claims took 18 minutes 29 seconds, about 44 seconds per claim on average. The run in September took 2 minutes 47 seconds, so the provider's speed varies a lot. A per-claim 95th percentile can't be measured without a run record (OBS-04).
- **Limits to scaling.** SQLite in one file, an in-memory agent checkpointer, fixed localhost URLs (Q-11) and the polling dashboard all suit one machine. Running several agents at once, or running off one machine, needs a server database and durable agent state. ADR-02 names that as a later build.

## 8. Extensibility

These extension points exist and are used today:

- **The instructions are data** (AP-3, ADR-05). Changing `backend/instructions/queue.md` or `claim.md` changes the agent's next run with no code change, and scoring measures the effect. The wording and the manual are looked up a section at a time (ADR-16), so a longer manual doesn't grow every prompt.
- **The model is configuration.** `MODEL_NAME` swaps the model, including `openrouter/free`, through the same OpenRouter client.
- **The tool sets are built in one place.** `tools_for(claim_id)` and `queue_tools(run_id)` in `agent/tools.py` assemble the tools for a claim agent and for the queue agent. A new tool is a new backend operation plus one function, and the naming test keeps the two in step.
- **One API for every client** (ADR-01, AP-2). The dashboard, the agent, scoring and the operator all use the same operations, so a new client needs no new path into the store.
- **Scoring is its own package** (ADR-09). New measures go into `scoring/` without touching the backend or the agent.
- **Environment-driven paths.** `UNDERCOVER_DB` picks the store and `UNDERCOVER_API` picks the dashboard's backend. The end-to-end tests use both to run beside the developer's servers.

Proposed in the spec or the plan, and not approved, so not drawn: integer cents (ADR-06), the backend checking the thread id (ADR-07 (b)), a seed swapped in when complete (G-04), a per-claim run record of model, time and tokens (G-05, OBS-04), a saved scoring report (G-06, OBS-06), refusing a payout above the amount claimed (Q-07), a configurable backend URL (Q-11), and the handler's id on a sign-off (Q-15). `AGENTS.md` names later builds, such as durable state, a swarm and AWS, but none has a design approved in `docs/`, so none is drawn.

## 9. Observability and operations

| Capability | What exists | What doesn't |
| --- | --- | --- |
| Health check | `GET /api/health` returns `{"status":"ok"}`. The end-to-end tests wait on it | No liveness or readiness probes, since nothing is deployed |
| Logs | uvicorn's access log: method, path, status and time (OBS-05). The agent's console output: one line per claim, then the run's summary (OBS-03) | No log aggregation |
| Activity trail | Every agent step, section read, failure, decision, payment and sign-off in the store, with times in UTC (OBS-01, OBS-02), shown on the claim page. Each run's cap, model, to-do list and summary, shown on the queue page | Cleared by a reseed |
| Quality | `uv run -m scoring`, against the targets in NFR-QUAL-01 | The report isn't saved (OBS-06) |
| Performance | `uv run -m scoring.latency`, 1,000 reads with p50 and p95 | No per-claim timing or token count (OBS-04) |
| Metrics and traces | None | No metrics or tracing system, and none is required for a local pilot |
| Runbook | F-01 to F-05 and F-11 to F-13 in `docs/STATUS.md`, with the `return_claim` command | |
| Quality gate | `npm run check` and the pre-commit hook: ruff, pyright, pytest at 80%, ESLint, Prettier, tsc, vitest at 80%, and Playwright on its own ports (8001 and 5174) and database. The review agent reviews each change against `docs/REVIEW.md` and reruns its checks | No CI pipeline |

## 10. Where the implementation and the specification differ

None known. On December 10, 2026 the specification was rewritten to describe the pilot as built, which settled the differences this section used to list (X-01 to X-08), and change `manish-harness` updated the specification in the same branch as its code.

## 11. Assumptions and unresolved questions

Assumptions in this document, each from the spec (section 16):

- One machine, reached only from localhost (A-04). One agent run at a time (A-02).
- All data is invented, so sending it to the model provider and keeping it in steps is acceptable (A-03).
- Claim id order is arrival order, which the queue agent's instructions use (A-01).

Unresolved, and owned by UnderCover or the engineer:

- **SEC-03 clarification (plan D-03):** the held-out store can't be served to the agent until the engineer clarifies SEC-03 and FR-DATA-01 in the spec.
- **Q-13:** whether claim data may go to an outside model provider, and how long steps are kept. It must be decided before any real claim.
- **Q-06:** what happens to a referred claim. Today it shows as decided.
- **Q-07 and Q-10:** payout caps beyond the $1,000 hold, and money as floats.
- **Q-11 and Q-12:** a configurable backend URL, and measuring the agent against injected instructions.
- **Approvals:** the head of claims operations hasn't confirmed the scope, the accuracy targets or the limit boundary (`docs/specs/governance.md`). Operational readiness and the data sent to the model provider are still pending with the engineer.
- **NFR-PERF-01 and NFR-COST-01** can't be measured without a run record (OBS-04, not approved).

## 12. Validation

Checked on December 10, 2026 against the documents and the code, after change `manish-harness`:

- Every container in the diagram maps to a path in section 2 that exists in the repository, and every arrow to code that makes that call or read: `agent/tools.py`, `agent/main.py`, `backend/main.py`, `backend/database.py`, `scoring/score.py`, `scoring/__main__.py`, `dashboard/src/api.ts` and `dashboard/vite.config.ts`.
- The 21 operations were read from `backend/main.py`. The ports and bindings are from `package.json`, `dashboard/vite.config.ts` and the checks recorded in `docs/STATUS.md`.
- The ADRs follow `docs/specs/architecture.md`, including ADR-12 to ADR-16 from change `manish-harness`.
- Nothing proposed and unapproved is drawn. The held-out store is marked as not yet in use.
- The Mermaid source wasn't run through a Mermaid renderer, since none is installed (see the note on the exports). The SVG is drawn by hand from the same nodes and arrows, and the PNG is a Chromium render of that SVG, made with Playwright's Chromium.
