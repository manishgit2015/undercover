# Architecture, integration and decisions

Part of the product specification. `docs/SPEC.md` summarizes the product, explains the IDs and the labels, and indexes every area file. This file covers the components, their principles and integrations, the standards and the decisions.

## Solution architecture

The container diagram, the flows, the trust boundaries and the data ownership are in `architecture/high-level-architecture.md`.

### Components

| Component | Responsibility | Technology |
| --- | --- | --- |
| Backend | The only owner of state and of the rules: the lifecycle, the payment hold, sign-off, failures and returning a claim. Stores each run with its claims, their cost and their time, and works out its summary. Copies the labelled claims for an evaluation, and scores it (`backend/evaluations.py`). Serves the instructions, and the wording and the manual a section at a time | FastAPI on uvicorn, SQLAlchemy Core on Supabase's Postgres or SQLite, Python 3.12, uv |
| Dispatcher | Works a run's claims with up to N claim agents at once. Lists them, sends each to a worker, retries one that hits a rate limit or a timeout, and leaves one that can't be finished as it is. It has no model and saves nothing | A LangGraph graph (`agent/dispatcher.py`) that fans out with `Send`, with `max_concurrency`, a `RetryPolicy` and an `error_handler` |
| Claim agent | Reads and decides one claim from a clean start through the backend's API, looks up the sections of the wording and the manual it needs, and records its steps. Its graph pays an approval, waits when the backend holds one, and saves its progress after every step. The harness (`agent/main.py`) runs it, fails a claim it leaves undecided, and reports the claim in one line from the backend's record | A LangGraph graph (`agent/graph.py`) on OpenRouter, with a limit of 30 model calls, a 120-second timeout and two retries per call, and a Postgres checkpointer on Supabase |
| Agent's service | Starts a dispatch when the backend asks it to, one run at a time, and marks one that ended with the last service as stopped. Carries on with a claim once a handler has signed it off, one at a time, and picks up the ones signed off while it was away. It has no rules of its own | FastAPI on uvicorn, port 8002, localhost only |
| Dashboard | Shows state and steps, and sends a handler's sign-off | React, Vite, TypeScript (strict) |
| Scoring | Scores the queue's recorded decisions against the handlers' and our targets, and checks API latency | Python, `httpx`, in `scoring/` |
| Seed data | The business records the backend starts from | JSON and Markdown in `data/` |
| Evaluation data | The answer key, read by `backend/evaluations.py` at seeding and by scoring | `data/evals/` |

### Architectural principles

- **AP-1: The backend enforces every business rule.** The agent's instructions describe the rules, but the backend is what makes them hold. A model that ignores its instructions can't pay a held claim, decide twice or pay the wrong amount.
- **AP-2: The agent has no privileged path.** It uses the same public API as everything else. It saves its own progress in the database, and never reads or writes UnderCover's records there.
- **AP-3: Instructions are data.** They live in the backend and are served to the agent, so changing them is a reviewed file change, not a code change.
- **AP-6: Our code keeps the rules the model might forget.** Choosing the claims, keeping to N at once, retries and failure counting are in our code and the backend, where tests pin them down. No model has a part in them.
- **AP-4: The answer key stays away from the agent.** One backend file reads and queries it, and only the evaluation operations return anything from it. No operation the agent uses does (SEC-03).
- **AP-5: Keep it simple** (`CODE_STANDARDS.md`). One process per component, no queue broker and no ORM.

## Integration design

| ID | Integration | Contract | Failure handling |
| --- | --- | --- | --- |
| INTG-01 | Agent to backend | HTTP JSON at `http://127.0.0.1:8000`, 30-second timeout per request. Not `localhost`: Windows tries IPv6 first, which costs 2 seconds on every connection. A refusal goes back to the model as text ("Refused with status 403: ..."), so the model can respond to it | A refused start, instructions fetch or step record ends the run (`BackendError`). A refused tool call goes back to the model |
| INTG-02 | Agent to OpenRouter | OpenAI-compatible chat API at `https://openrouter.ai/api/v1`, key from `OPENROUTER_API_KEY`, 120-second timeout per call | A failed call is tried again twice. If it still fails with a rate limit or a timeout, the claim waits and carries on (F-17). With any other error the claim fails and the dispatch moves on (F-02) |
| INTG-06 | Agent to Langfuse | Langfuse's LangChain callback handler, at `LANGFUSE_BASE_URL`, only when its keys are set | Traces are sent in the background. A failure to send never fails a claim |
| INTG-03 | Dashboard to backend | Same-origin `/api` requests through Vite's proxy, to `UNDERCOVER_API` or `http://127.0.0.1:8000` | Errors are shown in the page. Refreshing keeps the last data shown |
| INTG-04 | Backend to `data/` | Read at seed time only, `data/evals/` by `backend/evaluations.py` alone | Every file is read and checked first, and the store is replaced in one transaction, so a failure leaves the old store (F-09) |
| INTG-07 | Backend to Supabase | Postgres through the session pooler in `DATABASE_URL`, TLS required, at most 4 connections | A request that can't connect within 10 seconds fails with 500 (F-15) |
| INTG-08 | Claim agent to Supabase | LangGraph's Postgres checkpointer through `DATABASE_URL`, TLS required, at most 4 connections, in our schema | Work that finds them all busy waits, for up to 2 minutes. A failure to save fails the claim, as any error does |
| INTG-09 | Backend to the agent's service | `backend/agent_service.py` makes every call, at `UNDERCOVER_AGENT` or `http://127.0.0.1:8002`, with a 5-second timeout: `POST /claims/{claim_id}/resume`, after the sign-off is saved and answered, `POST /dispatches` with N, and `POST /evaluations` with N, the set and `tiny`. The dashboard reaches the service only through the backend, and the claim agent has no tool that starts a run | The sign-off stands, the backend logs a warning, and the claim waits for the service's next start or the next dispatch (F-14). A start gets 409 or 503 with the reason (F-18) |
| INTG-05 | Scoring to `data/evals/` and the backend | Reads the labels of the queue's claims from `data/evals/`, and the recorded decisions through `get_claim` at `http://127.0.0.1:8000` | A backend that isn't running stops the scoring with a connection error |

**[OPEN] Q-11**: the backend URL is fixed in `agent/tools.py` and `scoring/score.py`. Making it configurable is a small change, not needed while everything runs on one machine.

## Engineering standards

These come from the companion documents and apply as written:

- **Code** (`CODE_STANDARDS.md`): keep it simple, comment only when necessary, a short README, no emojis, no overly defensive code, always `uv run`, and strict TypeScript with no `any`.
- **Process** (`PROCESS.md`): tests with every change, tests never call a model, `npm run check` before handing over, never `--no-verify`, never lower a threshold or turn off a rule to get a green run, keep `STATUS.md` current, never push, and don't open `data/evals/` unless asked.
- **API** (`TECH_STACK.md`): API-R1 and API-R2 in `specs/api.md`.
- **Brand** (`BRAND.md`): fonts, colors, surfaces and tone, with money as $1,250.00.
- **Review** (`REVIEW.md`): every change is reviewed against this specification, its change folder and `REVIEW.md` before it's merged.

## Architecture decisions

| ID | Decision | Status | Alternatives and trade-offs |
| --- | --- | --- | --- |
| ADR-01 | The backend is the only owner of state and rules. The agent and the dashboard are clients of the same API | Accepted | Letting the agent write to the database would be simpler, but the payment hold would then depend on the model behaving |
| ADR-02 | SQLite in one file, no ORM | Replaced by ADR-19 on December 25, 2026. SQLite stays for the tests | Postgres would allow several agents at once, at the cost of a server to run |
| ADR-03 | The dashboard polls every 2 seconds rather than receiving pushed updates | Accepted | Server-sent events would show steps sooner and cut requests, at the cost of more moving parts |
| ADR-04 | "Over $1,000" means strictly greater than the limit | Accepted (Q-03) | Greater-or-equal would hold $1,000.00 exactly |
| ADR-05 | The agent's instructions are Markdown in the backend, `backend/instructions/claim.md`, served without the policy wording since change `manish-harness` | Accepted | Storing them in the database would allow editing in the dashboard, which BN-11 rules out |
| ADR-06 | Money as a float rounded to cents | Accepted as built. Open to change (Q-10) | **Integer cents**: no rounding errors, but a breaking change to the schema, the API and the dashboard. **Decimal strings in JSON**: exact, but awkward for the model's tool calls. Recommendation: switch to integer cents before any real money |
| ADR-07 | The agent acts only on the claim it started (SEC-05) | Accepted: (a), on December 8, 2026 (change `manish-mvp`, decision D-07) | **(a) Bind the tools to the run's claim id**, built. Agent change only, but the backend still trusts any client. **(b) Require the thread id** on `record_decision` and `pay_claim`, checked by the backend. Recommended once the agent runs remotely. **(c) Accept the risk** |
| ADR-08 | A claim stuck in progress is recovered with `return_claim` (F-03) | Accepted: (a), on December 8, 2026 (change `manish-mvp`, decision D-07) | **(a) An operator operation** that keeps the steps, built. **(b) A reseed of one claim** from the command line, bypassing the API. **(c) The full reseed only** |
| ADR-09 | The scoring command is a separate package, outside the backend and agent, and reads `data/evals/` directly | Accepted on December 8, 2026 (change `manish-mvp`, decision D-01). Changed on December 27, 2026 by ADR-23: the backend scores evaluations itself, and the command scores only the queue | It checks our accepted targets, by difficulty and to the cent, which an evaluation doesn't. The backend never imports scoring |
| ADR-10 | Each state change is one conditional update (`UPDATE ... WHERE status = ?`), and no row changed means 409, or the claim as it stands for a repeat (ADR-20) | Accepted on December 8, 2026 (change `manish-mvp`, decision D-04) | `BEGIN IMMEDIATE` transactions would also serialize writers, but hold a write lock across the read and change every request's connection handling |
| ADR-11 | The held-out claims are scored from a separate store that holds them and none of their decisions | Replaced on December 27, 2026 by ADR-23. It was never used, because Q-17 was open | Scoring the queue only would leave the held-out targets unmeasured |
| ADR-12 | The to-do list, the claim agent and the lookup are our own tools on LangChain's `create_agent`, with LangChain's model-call limit and retry middleware | Replaced on December 27, 2026 by ADR-22, with the to-do list removed. The lookup is still our own tools | Deep Agents has all of these built in, but would add another agent framework. LangChain's to-do middleware keeps the list in the agent's memory, where the dashboard can't see it |
| ADR-13 | The queue agent hands a claim to a claim agent through a `work_claim` tool, which runs the claim agent in our code and returns one line built from the backend's record | Replaced on December 27, 2026 by ADR-22. A claim is still reported in one line from the backend's record | Passing the claim agent's final message back would be simpler, but would let a claim's documents reach the queue agent |
| ADR-14 | Failures are counted in the backend, by `fail_claim`. Since ADR-20, a stop isn't a failure | Accepted on December 10, 2026 (change `manish-harness`, decision D-04) | Counting in the agent's code would lose the count when its process stops, and failures count across runs |
| ADR-15 | The check for missed claims is our code, after the queue agent ends, with at most two reminders | Replaced on December 27, 2026 by ADR-22. With code choosing the claims, none can be missed | A tool the model must remember to call could be skipped. A middleware hook would be harder to read and test |
| ADR-20 | The claim agent is a LangGraph graph with a Postgres checkpointer, saved after every step, and once at the end when only a signed-off claim's payment is left (D-21). A stopped claim carries on from there, and the backend answers a repeated decision or payment with the claim | Accepted on December 25, 2026 (change `manish-durable`, decisions D-02, D-07, D-08, D-11 and D-16), and D-21 on December 26, 2026 | Starting a stopped claim again would repeat its model calls, and counting the stop as a failure would send it to a handler too soon. A step can run twice after a stop, so the operations that matter had to be safe to repeat. |
| ADR-22 | A dispatcher with no model works the queue: a LangGraph graph that fans out with one `Send` for each claim, up to N at once. Each claim keeps its own thread and saver, a rate limit or a timeout is retried as the same attempt, and an error never stops the dispatch | Accepted on December 27, 2026 (change `manish-swarm`, decisions D-01, D-07, D-08 and D-09) | A model choosing the next claim cost money and time, and followed a fixed rule anyway. Saving the dispatcher's own progress isn't needed, since the claims in progress say what's left. A shared thread or a subgraph would tie a claim that waits days for a sign-off to its run. LangGraph up to 1.2.17 raised a handled error again, so it had to move up |
| ADR-23 | The backend holds the labels and scores evaluations, which work copies of the labelled claims through the same dispatcher and rules. One file reads and queries the labels, and the seed keeps only the decision, the payout, the set and `tiny` | Accepted on December 27, 2026 (change `manish-swarm`, decisions D-03, D-04, D-12 and D-13) | The head of claims operations wants to compare evaluations on a page, which a command's output can't do. The labels are now one mistake away from the agent, so tests check every operation, step and prompt (VC-53, VC-89). Copies in the claims table are worked by the same code as real claims, where a second table or store would need its own |
| ADR-21 | A sign-off is recorded by the backend, which then tells a small service of the agent's to resume the claim. The agent pays | Accepted on December 25, 2026 (change `manish-durable`, decisions D-09, D-10 and D-12) | Paying in the sign-off request would leave the agent's own record of the claim unfinished. Polling for sign-offs would be slower and cost requests. The message is only a nudge: the service checks the claim with the backend, so a lost or repeated message does no harm |
| ADR-19 | UnderCover's records are on Supabase, and SQLite serves the tests, through one set of SQLAlchemy Core tables and queries | Accepted on December 25, 2026 (change `manish-durable`, decisions D-04 to D-06, D-13 and D-14) | A Postgres and a SQLite version of each statement would drift apart. The tests never run on Postgres, so a compile test and checks on the real database cover it. Each request pays the round trip to Supabase, about 146 ms from the developer's machine |
| ADR-18 | The claim agent's work is traced with Langfuse's callback handler, with a session for each claim's thread | Accepted on December 25, 2026 (change `manish-durable`, decision D-17) | The steps in the store show what the agent did, but not its prompts, tokens or timings. |
| ADR-17 | The payout rules are code in the backend, `backend/payout.py`, behind `calculate_payout`, and the agent's tool is bound to its claim | Accepted on December 25, 2026 (change `manish-durable`, decision D-15) | Letting the model work out payouts from the wording gets the arithmetic wrong more often. A tool that takes a policy id, as in the lab, would let the model name another customer's policy |
| ADR-16 | The agent reads the wording and the manual through `list_sections` and `read_section`, a section at a time, from copies stored at seed time | Accepted on December 10, 2026 (change `manish-harness`, decision D-10) | Full-text search would find words a contents page misses, but adds a search tool for 26 sections. A handler works from the contents |
