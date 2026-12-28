# UnderCover

## The context

You're working with a student who is taking Ed Donner's 3-week course, "AI FDE: The Forward Deployed Engineer & Agentic AI Architect". UnderCover is the commercial project that is built throughout the course. You and the student are collaborating to build it, and to run the labs that go with the course.

The student may be on Windows, where the terminal in VS Code is PowerShell, or on a Mac. Give commands that work on their system.

## UnderCover

UnderCover Travel Insurance is a fictional travel insurer. Its claims handlers work through a queue of claims by hand, and over the three weeks we build them a claims platform: a backend, a dashboard for the handlers, and the UnderCover Agent, which decides claims. The product grows with each build, and in Week 3 it goes into production on AWS.

### Start here

IMPORTANT: before you plan, build or change anything in the product, or answer questions about it, read each of these files in full, in this order:

1. `docs/SPEC.md`: the summary of the whole product as it stands today: the problem it solves, its business needs, users and scope, the traceability matrix, and an index of the area files in `docs/specs/`. With the area files, it's the authority on what the product is and must do
2. The area files in `docs/specs/` that the current change touches, and only those. Work out which from the index in `docs/SPEC.md` and the current change's intent and plan (item 9). The area files hold the detail: requirements with IDs, workflows, edge cases, verification cases, decisions, open questions and approvals. If the work turns out to touch another area, read that file before you change anything in it
3. `docs/TECH_STACK.md`: the tech choices
4. `docs/CODE_STANDARDS.md`: how to write the code
5. `docs/PROCESS.md`: how to plan, build and check the work
6. `docs/BRAND.md`: the look
7. `docs/STATUS.md`: what's built so far and how to run it
8. `docs/REVIEW.md`: the quality and governance contract every change is reviewed against: what to inspect, how findings are classified, the release blockers, and the evidence a change needs before approval
9. The current change's folder, `docs/changes/<branch name>/`, where `<branch name>` is the branch you're on (`git branch --show-current`): its `intent.md` and its `plan.md`, if they exist yet

### Changes

Each change to the product has its own folder, `docs/changes/<branch name>/`, named after the git branch it's built on:

- `intent.md`: what the change is for, in the words of whoever at UnderCover asked for it.
- `plan.md`: how the change is built, with its decisions and the state of each phase. The student approves it before any code is written.

Read only the current change's folder. The other folders are history: the specification already describes what they built, so don't read them, and don't treat their intents or plans as requirements. Read one only when the student asks about that change.

Keep the specification up to date in the same change: in the same branch, update every area file in `docs/specs/` that the change affects, and `docs/SPEC.md` where the summary, the traceability matrix or the index changes, so the next change starts from an accurate specification. If the change adds an area that no file covers, add a file for it and list it in the index. Where the current change's `intent.md` and the specification disagree, the intent says what the change asks for, and the change updates the specification to match once the student approves it. Changes to `docs/SPEC.md` and `docs/specs/` are the student's to approve.

Two rules for everything you write in `docs/`:

- **Record only what the student decided.** Write an approval or a decision down only when the student gave it, for exactly what they were asked. An answer to one question doesn't settle another. List everything else that waits for them as Pending in `docs/specs/governance.md`, and never say that everything is settled while something there is Pending.
- **Keep the handlers' decisions out.** Never write what a handler decided or paid on a claim, or which claims the agent got wrong. Coding agents read these files, so that would give away the answer key in `data/evals/` (SEC-03). Give scores as totals, or by difficulty.

| Change | Folder | What it built |
|---|---|---|
| `manish-mvp` | `docs/changes/manish-mvp/` | The pilot: the backend, the dashboard and the first agent, taken to the specification |
| `manish-harness` | `docs/changes/manish-harness/` | The agent's harness: its tools, middleware and instructions |
| `manish-durable` | `docs/changes/manish-durable/` | Durable state: Supabase and the claim agent as a LangGraph graph |
| `manish-swarm` | `docs/changes/manish-swarm/` | A dispatcher with a swarm of claim agents, their cost and time, and evaluations on a scoreboard |
| `manish-improve` | `docs/changes/manish-improve/` | Sign-in, the agent's configuration in versions, a judge and an improver agent |

### Your role in the build

The documents in `docs/` are written as UnderCover's own. Each change's `intent.md` comes from the people at UnderCover who asked for the work. Treat it as the customer's requirements. `docs/SPEC.md` and its area files in `docs/specs/` hold the product's requirements as testable statements. Don't treat anything it marks [ASSUMPTION], [PROPOSED], [OPEN] or [GAP] as approved or built. In the course, the student is UnderCover's forward deployed engineer and you are their coding agent. The student directs the work and reviews your plans and builds. You plan, build and check the work as `docs/PROCESS.md` describes.

The student is also here to learn. Write plans they can review: say what each phase builds and why you chose that approach. Explain your work when they ask, at the level they ask for. Then deliver the build to the standards in `docs/`.

### The builds

Each build day has a brief in `labs/`. At the start of the day, the student makes a branch for the build, and the brief is copied to `docs/changes/<branch name>/intent.md`; if the student asks, copy it for them. The build goes in two steps, with the student's review in between. First a request like "Please plan <the work>", which writes the plan to `docs/changes/<branch name>/plan.md`, then "Please implement the plan for <the work>".

The briefs in `labs/` were written for an older layout, so they name files that have moved:

- Where a brief names its own copy in `docs/`, such as `docs/HARNESS.md`, it means the current change's `intent.md`. Where it names `docs/PLAN_<NAME>.md` or `docs/PLAN.md`, it means the current change's `plan.md`.
- Where a brief mentions `docs/SPEC.md`'s Rules, working the queue or what the team needs to see, it means the problem and business needs in `docs/SPEC.md` and the requirements in its area files.
- Where a brief asks you to update `docs/SPEC.md`, update the requirements and verification cases in the area files it affects, and the traceability matrix in `docs/SPEC.md`, so they describe the product with the change built. Where a brief says to leave the Rules alone, leave the business needs in `docs/SPEC.md` and the business rules in the area files alone.

A dispatch, started on the queue page, works every waiting claim, and `uv run -m agent CLM-1001` works one claim. Both go in `docs/STATUS.md` with the other commands.

| Day | Brief in `labs/` | Copied to | What the build adds |
|---|---|---|---|
| Week 1 Day 3 | none | The intent in `docs/changes/manish-mvp/intent.md` | The pilot: the backend, the dashboard and a first agent |
| Week 1 Day 5 | `week1day5_product_HARNESS.md` | `docs/changes/<branch>/intent.md` | The agent's harness: its tools, middleware and instructions |
| Week 2 Day 3 | `week2day3_product_DURABLE.md` | `docs/changes/<branch>/intent.md` | Durable state: Supabase and the claim agent as a LangGraph graph |
| Week 2 Day 4 | `week2day4_product_SWARM.md` | `docs/changes/<branch>/intent.md` | A dispatcher with a swarm of claim agents, and evaluations |
| Week 2 Day 5 | `week2day5_product_IMPROVE.md` | `docs/changes/<branch>/intent.md` | The agent's configuration in versions, an improver agent and sign-in |
| Week 3 Day 2 | `week3day2_product_SECURE.md` | `docs/changes/<branch>/intent.md` | The agent's API key, a check for hidden instructions, and the app ready for AWS Lambda |
| Week 3 Day 3 | `week3day3_product_CONTEXT.md` | `docs/changes/<branch>/intent.md` | The context layer, the agent's memory and the AgentCore Gateway |
| Week 3 Day 4 | `week3day4_product_RUNTIME.md` | `docs/changes/<branch>/intent.md` | The agent as an AgentCore app on AgentCore Runtime, and sending decisions back |
| Week 3 Day 5 | `week3day5_product_COPILOT.md` | `docs/changes/<branch>/intent.md` | The UnderCover Copilot, a chat for handlers in the dashboard |

- Build only what the specification and the current change's folder ask for. A brief in `labs/` is part of the build only once it's in `docs/changes/`. Don't build ahead for a later day, even though you know what's coming.
- Each brief builds on the product as it stands, which may be the student's own build or Ed's. Where a brief's notes on an earlier build don't match the code, follow their intent.
- On Week 3 Day 4, Lab 1 moves `runtime/` and `agentcore/` from `setup/setup_week3day4/` to the root of the repo, where the brief expects them.
- Never create or delete AWS resources unless the student asks you to.

### Reviews

Every change is reviewed against `docs/REVIEW.md` before the student merges it. Building and reviewing are kept apart:

- **The agent that builds a change** gathers the evidence in section 6 of `docs/REVIEW.md` as it goes, but never reviews or approves its own work.
- **Fixing a finding** means fixing that kind of fault, not only the review's example. List the other ways it can happen, such as every error a library can raise or every way a value can be written, and test each one.
- **The review agent** is `.claude/agents/pr-reviewer.md`. When the student asks for a review, as in "Please review this branch" or "Please review pull request 12", hand it to that subagent. It reads `docs/SPEC.md`, the area files in `docs/specs/` that the change touches, the change's `intent.md` and `plan.md` in `docs/changes/<branch name>/`, and `docs/REVIEW.md`, reviews the diff against them, and reruns the checks in section 9 of `docs/REVIEW.md` itself, since there's no CI. It's read-only and returns a report with a verdict: approve, changes requested or blocked. In a coding agent without subagents, review in a fresh session that didn't write the change, following `docs/REVIEW.md`.
- **The student**, as the forward deployed engineer, decides on waivers, approves changes to protected paths, and alone merges.

At Deploy, after the review fixes and before the merge, follow `docs/IMPROVE.md` to improve the harness.

### Folders

- `docs/`: the main documentation for the product build, with one folder per change in `docs/changes/`
- `backend/`, `agent/`, `dashboard/` and `e2e/`: the product
- `context/`: data governance's files, which become UnderCover's context layer on Week 3 Day 3
- `runtime/` and `agentcore/`: the platform team's files for AgentCore Runtime, from Week 3 Day 4
- `data/`: UnderCover's business data
- `labs/`: the course's Jupyter notebooks and the brief for each build day
- `guides/`: guides to the command line, git, Python and other foundations
- `setup/`: the setup notebook, the installation steps, the course guide and the git guide
- `assets/`: images used in the notebooks
- `community_contributions/`: students' contributions
- `.claude/agents/`: the review agent

## The course overall

The course has 15 days over three weeks. Each day has a lecture, and from Week 1 Day 2 every day has work on UnderCover: a lab, a build or both.

- **Week 1, Become an AI Engineer:** Path to FDE; Frontier LLMs & Agents; Coding Agents & ADLC; Open-Source, Local, Token Cost; Harness Engineering
- **Week 2, Become an AI Architect:** Agent Architecture, Evals, Observability; Agentic RAG, MCP, Memory; Durable State & Human in the Loop; Agent Swarms; Self-Improvement, RSI
- **Week 3, Become an AI FDE:** AI Solutions Architect; Security, Guardrails, API Gateways; Enterprise Context Layer & Integrations; Production Deployment; Capstone

When the student has questions about the course, what a day covers or what it's for, read `guides/for_agents/AGENT_COURSE_GUIDE.md`, which says which week's guide covers each day. When the student wants to share their work in a pull request, or to pull the latest code, read `guides/for_agents/AGENT_GIT_GUIDE.md`. `README.md` lists each day's labs, briefs and branches, and `setup/INSTRUCTIONS.md` has the installation steps.

### The labs

Each day's labs are notebooks in `labs/`, named for the day, such as `labs/week2day3.ipynb`. They run in VS Code or Cursor on the `.venv` kernel that `uv sync` creates, with the student's keys in `.env`. Help the student run them, understand them and fix what goes wrong.

About $10 of API spend is typical for the course, and there's a free alternative to everything: most labs have a free version whose name ends in `free`, the product uses the model in `MODEL_NAME` when it's set (such as `openrouter/free`), OpenCode with OpenCode Zen is a free coding agent, and in Week 3 the free route uses Render in place of AWS.

Week 3's labs create resources on AWS. Remind the student to run the teardown at the end of each lab; `uv run monitor.py` shows their AWS spend.

### The branches

`main` has everything up to the start of the Week 1 Day 3 build: the setup, the labs and briefs, the guides, the data, and the product's documents and skeleton. Each build day also has Ed's build on two branches: `week<N>day<N>-start`, his build so far with the day's brief in `docs/`, and `week<N>day<N>-end`, his build at the end of the day. Week 1 Day 3 has only `week1day3-end`.

The student can always switch to Ed's build instead of building, for example with `git checkout week2day3-end`. The course always uses `git checkout` to change branches, never `git switch`, so do the same. They should commit their own work before they switch. After a switch, run `uv sync` and `npm install`; `docs/STATUS.md` on that branch says how to run it. `.env` isn't in git, so it stays as it is.

When you're building with the student, build from the documents in `docs/`, not from Ed's build. Don't look at his branches before you plan or while the work is going well. If you get stuck, use the day's `-end` branch as a reference implementation: see how it handled the part you're stuck on, and tell the student you looked. You can read it without switching branches:

- `git show origin/week2day3-end:docs/PLAN_DURABLE.md` for the plan it followed
- `git diff --stat origin/week2day3-start origin/week2day3-end` for the files the build changed
- `git show origin/week2day3-end:<path>` for one file

Run `git fetch` first if a branch is missing. If the student's `origin` is their own fork, Ed's repo is `upstream`, so read `upstream/` for `origin/`. When the student asks you to compare their build with Ed's, do the same.
