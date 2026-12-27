# High-level architecture: the claims platform

| | |
| --- | --- |
| View | C4 level 2 (containers): the deployable processes, the stores and the external system, not classes or functions |
| As of | December 27, 2026, branch `manish-swarm`, with that change built. First drawn on December 8, 2026 for the pilot |
| Sources | `docs/SPEC.md` and its area files in `docs/specs/` (the product as built, including the ADRs in `docs/specs/architecture.md`), `docs/changes/manish-swarm/` (the current change's intent and its approved plan), `docs/TECH_STACK.md`, `docs/STATUS.md`, `AGENTS.md`, and the code in `backend/`, `agent/`, `scoring/`, `dashboard/`, with `playwright.config.ts` and `dashboard/vite.config.ts` |
| Scope | The product as built, running on one developer machine. Nothing is deployed (OOS-06) |
| Exports | [high-level-architecture.svg](high-level-architecture.svg) and [high-level-architecture.png](high-level-architecture.png), drawn from the Mermaid source below |

Every component in the diagram exists in the code. Nothing planned is drawn as built. Where the code and `docs/SPEC.md` disagree, section 10 records the difference rather than reconciling it.

## 1. Container diagram

```mermaid
flowchart LR
    handler(["Claims handler<br/>web browser"])
    operator(["Operator<br/>command line"])

    subgraph machine["Developer machine: localhost only, no sign-in"]
        dashboard["Dashboard<br/>React, Vite, TypeScript<br/>localhost:5173"]
        backend["Backend API<br/>FastAPI on uvicorn, 127.0.0.1:8000<br/>owns state and every rule<br/>runs, evaluations, failures, sections"]
        instructions["Agent instructions<br/>backend/instructions/claim.md"]
        db[("SQLite store<br/>undercover.db<br/>without Supabase, and in the tests")]
        seed["Seed command<br/>npm run seed"]
        records[("Business records<br/>data/: JSON, the wording, the manual")]

        secrets["Secrets<br/>.env"]

        subgraph agentzone["The agent: a service and a command"]
            dispatcher["Dispatcher<br/>a LangGraph graph with no model<br/>up to 25 claim agents at once"]
            claimagent["Claim agent<br/>a LangGraph graph, one per claim<br/>tools bound to its claim, 30 model calls<br/>saved after every step"]
            service["Agent's service<br/>FastAPI on uvicorn, 127.0.0.1:8002<br/>one run at a time, signed-off claims"]
        end

        subgraph evalzone["Evaluation zone: data/evals/"]
            scoring["Scoring<br/>uv run -m scoring"]
            evals[("Answer key<br/>data/evals/")]
        end
    end

    subgraph internet["External: internet"]
        openrouter["OpenRouter<br/>openai/gpt-6-luna"]
        langfuse["Langfuse<br/>traces, only with its keys set"]
        supabase[("Supabase Postgres<br/>schema undercover<br/>records, and the claim agent's progress")]
    end

    handler -->|"uses"| dashboard
    dashboard -->|"/api proxy: poll every 2 s, start, sign-off"| backend
    backend -->|"reads"| instructions
    backend -->|"SQL over TLS, 4 connections, one conditional update per state change"| supabase
    backend -->|"the same SQL, when DATABASE_URL is empty"| db
    backend -->|"POST: start a run, resume a signed-off claim"| service
    service -->|"starts a run"| dispatcher
    service -->|"resumes its graph"| claimagent
    claimagent -->|"progress, 4 connections a process"| supabase
    claimagent -->|"HTTPS: traces"| langfuse
    operator -->|"runs"| seed
    seed -->|"reads"| records
    seed -->|"reads the labels and the held-out claims"| evals
    seed -->|"rebuilds the one in use"| db
    seed -->|"rebuilds the one in use"| supabase
    operator -->|"POST return_claim"| backend
    operator -->|"works one claim from the command line"| claimagent
    secrets -->|"keys, model name"| agentzone
    secrets -->|"DATABASE_URL"| backend
    dispatcher -->|"one per claim"| claimagent
    dispatcher -->|"HTTP JSON: run, claims, finish"| backend
    claimagent -->|"HTTP JSON: start, read, look up sections, decide, pay, steps, cost and time, fail"| backend
    claimagent -->|"HTTPS chat API: prompt with claim content"| openrouter
    operator -->|"runs"| scoring
    scoring -->|"HTTP GET: recorded decisions"| backend
    scoring -->|"reads labels"| evals

    classDef person fill:#073B4C,stroke:#073B4C,color:#FFFFFF
    classDef container fill:#FFFFFF,stroke:#073B4C,color:#073B4C
    classDef store fill:#E6FAF4,stroke:#073B4C,color:#073B4C
    classDef external fill:#118AB2,stroke:#118AB2,color:#FFFFFF
    class handler,operator person
    class dashboard,backend,instructions,seed,dispatcher,claimagent,service,secrets,scoring container
    class db,records,evals,supabase store
    class openrouter,langfuse external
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
| Blue | An external system, outside UnderCover's ownership. Supabase holds UnderCover's records, so it's drawn as a store, outside the machine |
| Red dashed boundary | The trust boundary: the developer machine, reached only from localhost |
| Amber dashed boundary | The evaluation zone: the answer key, which only the seed, for `backend/evaluations.py`, and scoring may read (SEC-03) |
| Thin dashed boundary | The agent's code, in two processes: the service, with its dispatcher and claim agents, and the command, which works one claim |
| Solid arrow | A synchronous call or file read, labeled with what it carries |

The product has no message broker and no events. Every interaction is an HTTP call, a SQL statement or a file read. Two calls are answered before their work is done: the backend's calls to start a run and to resume a signed-off claim each get 202, and the service works afterwards (ADR-21, ADR-22). The dashboard's live view polls on a timer (ADR-03), so the legend has no dashed arrow.

## 2. Components and responsibilities

| Component | Status | Responsibility | Technology | Where |
| --- | --- | --- | --- | --- |
| Claims handler | Person | Starts dispatches and evaluations, watches the queue and the agent's work, compares evaluations, reads the instructions, signs off payouts over $1,000 | Web browser | `docs/SPEC.md` section 1.4 |
| Operator | Person | Seeds the store, runs the agent on one claim, runs scoring and evaluations, returns a stuck claim. In the pilot, the forward deployed engineer | Command line | `docs/STATUS.md` |
| Dashboard | Existing | The queue, with the latest dispatch, its cost, time and summary, and a form that starts one (`/`). A claim in full with its live steps, the sections the agent read, any failures, the sign-off form, and who signed off and when (`/claims/:claimId`). The scoreboard, with a form that starts an evaluation (`/scoreboard`), and one evaluation's claims (`/scoreboard/:runId`). The claim instructions, read only (`/instructions`). No state of its own | React, Vite dev server, strict TypeScript | `dashboard/src/` |
| Backend API | Existing | The only owner of state and rules (ADR-01, AP-1): the claim lifecycle, working out a payout, the payment hold, sign-off, failures (ADR-14), dispatches and their summaries, evaluations and their measures (ADR-23), the cost and time of each claim, serving the instructions, and the wording and the manual a section at a time (ADR-16). 32 operations, each with an operation id and a one-line docstring and no optional inputs. It asks the agent's service to start a run, and tells it after a sign-off | FastAPI on uvicorn, Pydantic, SQLAlchemy Core, `httpx` | `backend/main.py`, `backend/runs.py`, `backend/work.py`, `backend/evaluations.py`, `backend/payout.py`, `backend/agent_service.py` |
| Agent instructions | Existing | What the claim agent is told, served by `get_instructions`, with neither document in them. Read from disk on each request, never written through the API (AP-3, ADR-05, SEC-08) | Markdown | `backend/instructions/claim.md` |
| Records | Existing | Settings (the limit, the wording, the manual and the plans), handlers, customers, policies, claims and evaluations' copies with their failures, decisions, sign-offs, payments, steps, runs with their claims, and each piece of work with its model calls. The labels and the held-out claims are in two tables of their own. Primary keys allow one decision, one sign-off and one payment per claim | Supabase's Postgres, in the schema `undercover`, or SQLite in one file, with the same tables and queries and no ORM (ADR-19) | `backend/database.py`, `DATABASE_URL`, or `UNDERCOVER_DB` when that's empty |
| Saved progress | Existing | The claim agent's conversation and place in its graph after every step, so stopped work carries on. A reseed empties it | LangGraph's Postgres checkpointer, in the same schema, or memory without `DATABASE_URL` (ADR-20) | `agent/checkpoints.py` |
| Seed command | Existing | Rebuilds the records from `data/`, never from `data/security/`, and from `data/evals/` only through `backend/evaluations.py`, in one transaction, and empties the saved progress. The backend also seeds on startup when there are no records | Python | `backend/seed.py` |
| Business records | Existing | The claims queue, policies, customers, plans, handlers, the payout limit, the policy wording and the claims manual | JSON and Markdown | `data/` |
| Dispatcher | Existing | Works a run: creates the dispatch or the evaluation, lists its claims, sends each to a worker with at most N at once, and finishes the run (ADR-22). It retries a claim that hits a rate limit or a timeout, and tries a failed one once more. It has no model, so it can't skip a claim | A LangGraph graph with `Send`, `httpx` | `agent/dispatcher.py` |
| Claim agent | Existing | Works one claim from a clean start: starts it, fetches the claim instructions, looks up the sections it needs, works out a payout, decides, and records every step. Its graph, not the model, pays an approval or waits for a sign-off. Its tools are bound to its claim (ADR-07 (a)), and it stops after 30 model calls. `try_claim` carries on with a claim that was stopped, fails a claim left undecided, and reports the claim in one line from the backend's record | A LangGraph graph of four nodes, saved after every step (ADR-20) | `agent/graph.py`, `agent/main.py` (`start`, `carry_on`, `try_claim`), `agent/tools.py` (`tools_for`) |
| Agent's service | Existing | Runs one dispatch or evaluation at a time in the background, when the backend asks. Carries on with a claim once a handler has signed it off, after checking with the backend that it's signed off and unpaid, and picks up the ones signed off while it was away (ADR-21) | FastAPI on uvicorn | `agent/service.py`, `agent/lock.py` |
| Secrets | Existing | `OPENROUTER_API_KEY`, `DATABASE_URL` and Langfuse's keys, with `MODEL_NAME` optionally. Read by the agent and the backend, and not in git | `.env`, passed by `npm run dev` and `npm run seed`, and loaded by `uv run -m agent` | `.env` |
| Scoring | Existing | Compares recorded decisions with the handlers', reported by difficulty against the targets. Also checks API latency. Kept outside the backend and the agent (ADR-09) | Python, `httpx` | `scoring/` |
| Answer key | Existing | The handlers' decisions and the held-out claims. The seed reads it for `backend/evaluations.py`, and scoring reads the queue's labels | JSON | `data/evals/` |
| OpenRouter | External | An OpenAI-compatible gateway to the model, `openai/gpt-6-luna` at low reasoning effort by default, with a 120-second timeout and two retries per call | HTTPS API | `https://openrouter.ai/api/v1` |
| Langfuse | External | Traces of the work on each claim: the model calls, tool calls, times and tokens. All the work on one thread is one session, tagged with its run. Nothing is sent without its keys | Its LangChain callback handler | `agent/tracing.py` |

Not drawn because the pilot has none: an identity provider, an API gateway, a cache, a message broker, object storage, a metrics stack, CI, and any cloud deployment. Each is either ruled out by the brief or belongs to a later build (section 8).

## 3. Key flows

**Running the queue** (W-01)

1. A handler chooses N, from 1 to 25, on the queue page and starts a dispatch. The backend asks the agent's service, which answers 202, or 409 while a run or the command is working. Nothing is written yet.
2. In the background, the dispatcher creates the dispatch, which marks any run still running as stopped (FR-LC-12). It lists every claim in progress, unpaid or waiting, oldest submitted first, and records them as the run's claims.
3. It sends each claim to a worker, with at most N at once. A worker runs a claim agent, as below, and prints one line built from the backend's record. A claim that fails is tried once more. One that hits a rate limit or a timeout waits and carries on as the same attempt, and is left in progress for the next dispatch when its tries run out.
4. `finish_run` ends the dispatch. The backend builds the summary from its records whenever the page asks, so no model writes it.

**Evaluating the agent** (W-10)

1. A handler chooses a set, all of it or its tiny five, and N on the scoreboard. The service starts the evaluation the same way.
2. The backend copies the set's claims under ids of their own, and the dispatcher works the copies. The queue isn't touched, and a held copy can't be signed off. Each copy's saved progress is deleted when it ends.
3. The backend works out the measures from its records and the labels when the scoreboard asks. Only `list_evaluations` and `get_evaluation` return the handlers' decisions or anything worked out from them.

**Working a claim** (W-01, W-02)

1. `try_claim` runs a claim agent, from a dispatch, an evaluation or `uv run -m agent CLM-1001`. A claim whose work was stopped carries on instead, on its own thread. Otherwise it calls `start_claim` with a new thread id. The backend moves the claim from `waiting` to `in_progress` in one conditional update. A second start gets 409, and the claim is left as it is.
2. The claim agent fetches the `claim` instructions and builds a run with the tools bound to that claim: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `calculate_payout` and `record_decision`. The graph's progress is saved after every step.
3. Each model turn goes to OpenRouter with the claim instructions and the tool results so far, including the claim's story and documents and each section read. Each tool call is an HTTP request to the backend. The agent records every message, tool call and tool result with `record_step` as it happens, and each section it reads as a `read` step.
4. `record_decision` moves the claim to `decided`, or to `waiting_for_sign_off` when an approval is over the limit. The graph then pays an approval with `pay_claim`, pauses when the backend holds it, or ends. Asking for the same decision or payment twice changes nothing (FR-LC-04, FR-PAY-06), so a step that runs again after a stop does no harm.
5. If the claim agent raises, after the retries, or ends without a decision, `try_claim` calls `fail_claim`. The claim goes back to `waiting` with its failure counted and its steps kept, or to `left_for_handler` on its second failure (ADR-14). A claim that's decided is never retried.

**Watching and signing off** (W-03, W-04)

1. The dashboard asks the backend through Vite's `/api` proxy every 2 seconds, or every second while a signed-off claim is being paid, so a new step or state shows within one refresh.
2. On a held claim, the handler picks an allowed handler and signs off. `sign_off_claim` checks the handler's right to approve over the limit, records the handler's name and the time, and moves the claim to `in_progress`. It pays nothing.
3. Once that's saved and answered, the backend tells the agent's service. The service checks the claim, resumes its graph from the pause, with no model call, and the graph pays. The claim is `decided`, and the page shows the payment with the handler and the time of the sign-off.
4. If the service can't be reached, the sign-off stands. The claim is paid when the service next starts, or by the next dispatch (F-14).

**Scoring** (W-06)

1. After a dispatch, the operator runs `uv run -m scoring`. It reads the labels from `data/evals/` and fetches each claim's recorded decision through `get_claim`.
2. It prints a line per claim, totals by difficulty, and the headline over every claim, manual ones included, against the targets. A claim left for a handler counts as undecided. It exits 1 if a target is missed.

**Reset and recovery**

- `npm run seed` rebuilds the records from `data/` and clears every decision, sign-off, payment, step and saved progress.
- A failed claim goes back to `waiting` on its own, and the next dispatch carries on with a claim that a stopped one left, with no failure counted. `return_claim` moves an undecided claim in progress back to `waiting`, to start it afresh, without counting a failure. Each keeps the claim's steps and clears its thread id, so a late step from the old attempt is refused. The runbook in `docs/STATUS.md` covers failure modes F-01 to F-05 and F-13 to F-19.

## 4. API and integration patterns

| ID | Integration | Pattern | Contract and failure handling |
| --- | --- | --- | --- |
| INTG-01 | Agents to backend | Synchronous REST over HTTP and JSON, to `http://127.0.0.1:8000`, 30-second timeout | A refused tool call goes back to the model as text ("Refused with status 403: ..."). A refused start leaves the claim as it is. A refused instructions fetch or step record fails the claim |
| INTG-02 | Agents to OpenRouter | Synchronous HTTPS, OpenAI-compatible chat API, 120-second timeout per call | A failed call is tried again twice. After a rate limit or a timeout the claim waits and carries on (F-17). After any other error it fails, and the dispatch moves on (F-02) |
| INTG-03 | Dashboard to backend | Same-origin `/api` requests, proxied by Vite to `UNDERCOVER_API`, or `http://127.0.0.1:8000` by default. Polls every 2 seconds | Errors show in the page, which keeps the last data shown |
| INTG-04 | Seed to `data/` | Files read at seed time only, `data/evals/` among them | Every file is read and checked first, and the records are replaced in one transaction, so a failure leaves the old ones (F-09) |
| INTG-05 | Scoring to `data/evals/` and the backend | Files read, then HTTP GET to the backend | Read-only. It writes nothing to the backend |
| INTG-06 | Agent to Langfuse | HTTPS, sent in the background, only when its keys are set | A failure to send never fails a claim |
| INTG-07 | Backend to Supabase | Postgres through the session pooler, TLS required, at most 4 connections. A request waits for its turn before it takes one of the server's threads | A request that can't connect within 10 seconds fails with 500 (F-15) |
| INTG-08 | Claim agents to Supabase | LangGraph's checkpointer, TLS required, at most 4 connections for each process | Work that finds them busy waits, for up to 2 minutes. A failure to save fails the claim |
| INTG-09 | Backend to the agent's service | `POST /claims/{claim_id}/resume`, `POST /dispatches` and `POST /evaluations`, answered with 202 before the work, 5-second timeout | The sign-off stands, with a warning in the log (F-14). A start that's refused or can't be made is explained on the dashboard, and changes nothing (F-18) |

API rules from `docs/TECH_STACK.md` and section 4 of the spec: every operation has an operation id, a one-line docstring and only required inputs (a test checks this). Paying is its own operation and takes the amount. Errors are `{"detail": "..."}` with 403, 404, 409 or 422, and a 500 is always a defect. Each tool is named after the operation it calls, which a test also checks. The dashboard's types in `dashboard/src/api.ts` are written by hand, and a test compares them with the backend's OpenAPI schemas.

## 5. Security and trust boundaries

| Boundary | What crosses it | Control |
| --- | --- | --- |
| TB-1: the developer machine | Nothing comes in from outside. The backend listens on `127.0.0.1:8000`, the agent's service on `127.0.0.1:8002` and the dashboard on `::1:5173` (SEC-11, checked in `docs/STATUS.md`) | Loopback binding only. The pilot assumes one machine (A-04) |
| TB-2: the model provider | The prompts: the instructions, the sections of the wording and the manual read, and each claim's story, documents and names. The API key goes in the request header | HTTPS. The key comes from `.env` and never appears in steps, responses or output (SEC-09, tested). Whether claim data may leave for a model provider is undecided (Q-13). It's acceptable with invented data |
| TB-3: the evaluation zone | The seed's reads, for `backend/evaluations.py`, and scoring's | Of the backend's and the agent's code, only `backend/evaluations.py` names `data/evals/` or queries the labels, and only `list_evaluations` and `get_evaluation` return the handlers' decisions. The agent refuses an id from the model that would lead a request there (VC-95). Tests check all three, and that no claim operation or step carries the handlers' decisions (SEC-03, VC-53, VC-89) |
| TB-5: Supabase | UnderCover's records and the claim agent's progress, which holds each claim's content | TLS is required. Our tables are in a schema of their own, which Supabase's web API roles can't use. The backend and the agent share one database user, so a test, not the database, keeps the agent away from the records (SEC-13) |
| TB-6: Langfuse | The same claim content as TB-2, in traces | HTTPS, and only when its keys are set. Q-13 covers it too |
| TB-4: untrusted claim content | Claim stories and documents, which may hold instructions to the AI (EC-12, `data/security/CLM-1901`) | The backend enforces the rules whatever the model does (AP-1, SEC-06): the payment hold, the exact payout, one decision. A test runs an agent that obeys the injection and shows it still can't pay |

**Authentication and authorization.** No one signs in (OOS-02). Anyone who reaches the dashboard can do everything it offers, including signing off as any allowed handler. The reviewer accepted this risk for the pilot (Q-05). Authorization is by rule, not by identity, and it lives in the backend:

- A held payout refuses every payment with 403, from any client and for any amount (SEC-01).
- Only `sign_off_claim`, by a handler whose record allows approving over the limit, lets a held claim be paid (SEC-02). Telling the agent's service about any other claim does nothing.
- Every state change is a single conditional update, so two requests at once make one change.
- The agent's tools are bound to its claim. That's an agent-side control: the backend still accepts any client's request for any claim (ADR-07 (a), with (b) recommended once the agent runs remotely).
- No operation writes the instructions or the wording (SEC-08).

**Secrets.** `OPENROUTER_API_KEY`, `DATABASE_URL`, which holds the database's password, and Langfuse's secret key are in `.env` or the environment. There's no secrets manager, which suits a single-machine pilot.

**Audit.** The store is the audit trail: each claim's thread id, steps, decision, sign-off and payment, with times in UTC, and the name of the handler who signed off. uvicorn's access log prints each request. A reseed clears it all, and no retention rule is set (Q-13).

## 6. Data ownership and persistence

| Data | Owner | Written by | Read by | Lifetime |
| --- | --- | --- | --- | --- |
| Claims, policies, customers, handlers, settings | Backend | Seed, and `create_evaluation` for the copies | Backend, which serves them through the API | Until the next reseed |
| Claim state, failures, decisions, sign-offs, payments, steps, runs, costs and times | Backend | Backend operations only | Dashboard, agent and scoring, through the API | Until the next reseed. One decision, one sign-off and one payment per claim, enforced by primary keys |
| Agent instructions | Backend (a reviewed file) | Git commits only | Backend, on each `get_instructions` request | Versioned in git |
| Business records in `data/` | UnderCover | Not written by the pilot | Seed, and scoring for the wording's section titles | Versioned in git |
| Answer key in `data/evals/` | UnderCover | Not written by the pilot | Seed, for `backend/evaluations.py`, and scoring | Versioned in git |
| Labels and held-out claims, copied from the answer key | Backend | Seed only | `backend/evaluations.py` | Until the next reseed |
| Agent progress | Agent | LangGraph's checkpointer | The claim agent, when it carries on | On Supabase until the next reseed. In memory, and lost with the process, without `DATABASE_URL`. |
| Secrets | Operator | Operator | Agent and backend | `.env`, outside git |

Money is a floating-point number rounded to cents (ADR-06). Switching to integer cents before any real money is recommended and not yet decided (Q-10).

## 7. Reliability and scalability

- **One process per component and one database** (AP-5, ADR-19). One dispatch, evaluation or command runs at a time against one backend, and a second is refused (NFR-CONC-01, FR-AGT-29). The dashboard and scoring are read-mostly clients.
- **Concurrent requests are safe** for the pilot's one backend. Each state change is one conditional SQL update, and a lost race returns 409, or the claim as it stands for a repeat, rather than a 500 or a double start. Tests cover two starts, decisions, payments and sign-offs at once.
- **Bounded runs.** A claim agent stops after 30 model calls. Each model call times out after 120 seconds and is tried again twice, and each backend request times out after 30 seconds. A run has at most 25 claim agents at once.
- **Failures put right.** A claim that fails goes back in the queue with its steps and is tried once more in the same dispatch. Its second failure leaves it for a handler. Failures are counted in the backend, so they survive the agent's process (ADR-14).
- **Work survives a restart.** A claim that's stopped by a crash, a kill or Ctrl+C carries on in the next dispatch from its last saved step, with no failure counted (ADR-20).
- **Connections are bounded.** The backend uses at most 4 of Supabase's connections, and each process of the agent 4, against a pool of 15. The backend lets in as many requests at once as it has connections, and the rest wait without holding a thread, so a burst from 25 claim agents can't stall it (EC-34).
- **Measured on December 27, 2026, on Supabase:** a dispatch of 12 claims with 25 claim agents allowed took 46 seconds, against 383 seconds for its claims one after another. A claim took 36 seconds on average in it, and 23 with 3 at once, and the extra time was spent waiting for the backend. With 25 at once a claim took 72 seconds on average, over the proposed 60, and all 25 were done in under 90 seconds (NFR-PERF-01). A sign-off was paid after 3.8 seconds. Supabase had at most 9 connections open during it. API reads were measured on December 25, 2026: a p95 of 2.2 ms on SQLite, against a 200 ms target, and 438 ms on Supabase, where each query is a trip over the internet (NFR-PERF-02).
- **Limits to scaling.** The fixed localhost URLs (Q-11), the polling dashboard and one run at a time all suit one machine. The records and the claim agent's progress are already on a server database, so what several runs at once still need is a way to share the unfinished claims: without one, a second run would carry on with a claim the first is still working, so it's refused.

## 8. Extensibility

These extension points exist and are used today:

- **The instructions are data** (AP-3, ADR-05). Changing `backend/instructions/claim.md` changes the agent's next run with no code change, and an evaluation measures the effect. The wording and the manual are looked up a section at a time (ADR-16), so a longer manual doesn't grow every prompt.
- **The model is configuration.** `MODEL_NAME` swaps the model, including `openrouter/free`, through the same OpenRouter client.
- **The tool set is built in one place.** `tools_for(claim_id)` in `agent/tools.py` assembles a claim agent's tools. A new tool is a new backend operation plus one function, and the naming test keeps the two in step.
- **One API for every client** (ADR-01, AP-2). The dashboard, the agent, scoring and the operator all use the same operations, so a new client needs no new path into the store.
- **Measures live in the backend** (ADR-23). A new measure goes into `backend/evaluations.py`, and every past evaluation gets it, because measures are worked out when they're asked for. The scoring command stays a package of its own (ADR-09).
- **Environment-driven addresses.** `DATABASE_URL` or `UNDERCOVER_DB` picks the database, `UNDERCOVER_API` the dashboard's backend and `UNDERCOVER_AGENT` the backend's agent service. The end-to-end tests use them to stay off the developer's servers and records.

Proposed in the spec or the plan, and not approved, so not drawn: integer cents (ADR-06), the backend checking the thread id (ADR-07 (b)), a saved scoring report (G-06, OBS-06), refusing a payout above the amount claimed (Q-07), a configurable backend URL (Q-11), and the handler's id on a sign-off (Q-15). `AGENTS.md` names later builds, such as AWS, but none has a design approved in `docs/`, so none is drawn.

## 9. Observability and operations

| Capability | What exists | What doesn't |
| --- | --- | --- |
| Health check | `GET /api/health` returns `{"status":"ok"}`. The end-to-end tests wait on it | No liveness or readiness probes, since nothing is deployed |
| Logs | uvicorn's access log: method, path, status and time (OBS-05). The agent's console output: one line per claim (OBS-03) | No log aggregation |
| Activity trail | Every agent step, section read, failure, decision, payment and sign-off in the records, with times in UTC (OBS-01, OBS-02), shown on the claim page. Each dispatch's claims, N, model and summary, shown on the queue page | Cleared by a reseed |
| Quality | Evaluations, compared on the scoreboard, and `uv run -m scoring`, against the targets in NFR-QUAL-01 | The command's report isn't saved (OBS-06). A reseed empties the scoreboard |
| Performance | `uv run -m scoring.latency`, 1,000 reads with p50 and p95. Each claim's time, tokens and cost in our own records (OBS-04), and in Langfuse's traces | No history beyond the next reseed |
| Traces | Langfuse, when its keys are set: each piece of work on a claim, with its model calls, times and tokens, in one session per thread, tagged with its run (OBS-07) | No metrics system, and none is required for a local pilot |
| Runbook | F-01 to F-05 and F-13 to F-19 in `docs/STATUS.md`, with the `return_claim` command | |
| Quality gate | `npm run check` and the pre-commit hook: ruff, pyright, pytest at 80%, ESLint, Prettier, tsc, vitest at 80%, and Playwright on its own ports (8001, 5174 and 8003) and database. The review agent reviews each change against `docs/REVIEW.md` and reruns its checks | No CI pipeline |

## 10. Where the implementation and the specification differ

None known. On December 10, 2026 the specification was rewritten to describe the pilot as built, which settled the differences this section used to list (X-01 to X-08), and changes `manish-harness`, `manish-durable` and `manish-swarm` updated the specification in the same branch as their code.

## 11. Assumptions and unresolved questions

Assumptions in this document, each from the spec (section 16):

- One machine, reached only from localhost (A-04). One agent run at a time (A-02).
- All data is invented, so sending it to the model provider and keeping it in steps is acceptable (A-03).

Unresolved, and owned by UnderCover or the engineer:

- **The quality targets:** the last dispatch missed all three (NFR-QUAL-01). The engineer reported on December 27, 2026 that the head of claims operations accepted the shortfall, which isn't recorded in their own words yet.
- **Q-13 (also for Supabase and Langfuse, which now hold claim data):** whether claim data may go to an outside model provider, and how long steps are kept. It must be decided before any real claim.
- **Q-06:** what happens to a referred claim. Today it shows as decided.
- **Q-07 and Q-10:** payout caps beyond the $1,000 hold, and money as floats.
- **Q-11 and Q-12:** a configurable backend URL, and measuring the agent against injected instructions.
- **Approvals:** the head of claims operations hasn't confirmed the scope, the accuracy targets or the limit boundary (`docs/specs/governance.md`). Operational readiness and the data sent to the model provider are still pending with the engineer.
- **SEC-13:** a database user of the agent's own, proposed for the move to the cloud.

## 12. Validation

Checked on December 27, 2026 against the documents and the code, after change `manish-swarm`:

- Every container in the diagram maps to a path in section 2 that exists in the repository, and every arrow to code that makes that call or read: `agent/tools.py`, `agent/main.py`, `agent/dispatcher.py`, `agent/graph.py`, `agent/checkpoints.py`, `agent/service.py`, `agent/tracing.py`, `backend/main.py`, `backend/runs.py`, `backend/evaluations.py`, `backend/agent_service.py`, `backend/seed.py`, `backend/database.py`, `scoring/score.py`, `scoring/__main__.py`, `dashboard/src/api.ts` and `dashboard/vite.config.ts`.
- The 32 operations were counted from the backend's OpenAPI schema. The ports and bindings are from `package.json`, `dashboard/vite.config.ts` and the checks recorded in `docs/STATUS.md`.
- The ADRs follow `docs/specs/architecture.md`, including ADR-22 and ADR-23 from change `manish-swarm`.
- Nothing proposed and unapproved is drawn.
- The Mermaid source wasn't run through a Mermaid renderer, since none is installed (see the note on the exports). The SVG is drawn by hand from the same nodes and arrows, and the PNG is a Chromium render of that SVG, made with Playwright's Chromium.
