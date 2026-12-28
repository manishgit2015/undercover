# Review: the engineering quality and governance contract

This document tells a reviewing agent, or a person, what to inspect in a change to UnderCover, how to classify what they find, what blocks a release, and what evidence a change needs before it can be approved. It applies to every change to the product (`backend/`, `agent/`, `scoring/`, `dashboard/`, `e2e/`), to its documents in `docs/`, and to the build configuration.

## 1. Authority and roles

### 1.1 Order of precedence

When documents disagree, the higher one wins, and the reviewer reports the conflict as a finding:

1. The specification of the whole product: `docs/SPEC.md`, which summarizes it and indexes the area files, and the area files in `docs/specs/`, which hold the requirement IDs, ADRs and approvals. Read `docs/SPEC.md` and the area files the change touches, at the change's head commit, where they must already describe the product with the change built.
2. The change's folder, `docs/changes/<branch name>/`: its `intent.md`, which says what the change is for, and its approved `plan.md`, with its recorded decisions. Only the folder of the change under review is read. The other folders are history.
3. This document.
4. `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`.

Anything the specification marks **[ASSUMPTION]**, **[PROPOSED]**, **[OPEN]** or **[GAP]** isn't approved or built. A change that builds it needs a recorded approval, in the spec or in the plan's decisions.

### 1.2 Who does what

Reviewing is separated from building.

| Role | Responsibility | Can't |
| --- | --- | --- |
| Author agent | Builds the change to the plan, with tests, and gathers the evidence in section 6 | Approve its own change |
| Review agent (`.claude/agents/pr-reviewer.md`) | Reviews the change against `docs/SPEC.md` and the area files it touches, the change's intent and plan, and this document, verifies the evidence, and gives a verdict | Edit, commit, push or comment. It reports only |
| Forward deployed engineer | Reads the verdict, decides on waivers, and is the only one who merges (`docs/specs/governance.md`, Q-16) | Waive a release blocker in an area they don't approve |
| Head of claims operations | Approves scope, business rules and accuracy targets (`docs/specs/governance.md`) | |

There's no CI. The mechanical facts are whether the tests pass, coverage, lint, types, answer-key isolation, tracked secrets, dependency vulnerabilities and lockfile integrity. The reviewer never takes the author's word for any of them. It establishes each one by running the checks in section 9 itself, on the head commit.

## 2. What to read before reviewing

1. `AGENTS.md`, then every document in section 1.1.
2. The change's `intent.md` and `plan.md` in `docs/changes/<branch name>/`: the plan's decisions table, and the phase or task the change claims to complete.
3. `docs/STATUS.md` and `docs/architecture/high-level-architecture.md`, for what exists today.
4. The change itself: every commit and the full diff against its base (`git diff <base>...HEAD`), not a summary of it.
5. The author's evidence for the change (section 6).

A reviewer doesn't open `data/evals/` (`docs/PROCESS.md`). Isolation from the answer key is checked by the tests and the checks in section 9, not by reading it.

## 3. What to inspect

Each check has an ID, so findings can cite it. Every check applies whenever the change touches its area.

### 3.1 Scope and traceability (R-SCOPE)

- **R-SCOPE-01:** every change traces to a requirement in the specification's area files or a task in the approved plan. Nothing is built ahead for a later day (`AGENTS.md`).
- **R-SCOPE-02:** nothing marked [PROPOSED], [OPEN] or [ASSUMPTION], and nothing declined in the plan's decisions, is built without a recorded approval.
- **R-SCOPE-03:** no change to a protected path without the approval its owner gives (section 3.10).
- **R-SCOPE-04:** a material change to the architecture or the scope has an updated, approved plan before it's built.
- **R-SCOPE-05:** the plan's criteria for the work are ticked, and each tick matches real evidence.
- **R-SCOPE-06:** flag any code that the specification doesn't describe: a behavior, an operation, a command, a screen, a field or a rule that no requirement, workflow or decision in `docs/SPEC.md` or its area files covers. Either the change updates the area file for it to describe it, with the forward deployed engineer's approval, or the code goes.
- **R-SCOPE-07:** the change keeps the specification up to date in the same branch. Every area file the change affects describes the product with the change built: each requirement, workflow, edge case, verification case or decision it adds, changes or removes. `docs/SPEC.md`'s traceability matrix and index still match the area files, and a new area has its own file in the index. An area file the change leaves untrue is a finding.

### 3.2 Business rules (R-RULE)

The backend enforces every rule (`docs/specs/architecture.md`, AP-1 and ADR-01). A rule held only by the agent's instructions or the dashboard isn't held.

- **R-RULE-01:** a payout over the limit in the settings waits for sign-off, and every payment of a held claim is refused with 403, from any client and for any amount (FR-PAY-03, SEC-01).
- **R-RULE-02:** the only path from held to paid starts with `sign_off_claim`, by a handler allowed to approve over the limit. The handler comes from the sign-in, never from the request. The sign-off records who and when, and the agent pays after it. Telling the agent's service about a claim that isn't signed off does nothing (SEC-02, FR-PAY-05, FR-AGT-28).
- **R-RULE-03:** the limit comes from the settings and never from code. It starts from `company.json` (FR-DATA-04).
- **R-RULE-04:** one decision and one payment per claim, the payment equal to the payout to the cent, and only the moves in `docs/specs/claims.md`'s claim states (FR-LC-02, FR-LC-04, FR-PAY-04, FR-PAY-06).
- **R-RULE-05:** each state change is a single conditional update, and a lost race gets 409, or the claim as it stands when it asked for the same decision or payment, never a 500 or a double change. An operation that inserts rows is tested with the same request sent twice, and with two at once.
- **R-RULE-06:** no real payment and no message to a customer (OOS-03, OOS-04).

### 3.3 API and contracts (R-API)

- **R-API-01:** every operation has an `operation_id`, a one-line docstring and only required inputs, and the API rules test still covers it (API-R1).
- **R-API-02:** errors are `{"detail": "..."}` with the status codes in `docs/specs/api.md`, in the refusal order of its operations table.
- **R-API-03:** `backend/models.py` and `dashboard/src/api.ts` stay in step, and the contract test passes (VC-03).
- **R-API-04:** a new or changed operation is reflected in `docs/specs/api.md`'s operations, and in `docs/STATUS.md`.
- **R-API-05:** no operation changes the policy wording or the manual, and the instructions change only by an approved proposal (SEC-08).

### 3.4 The agent (R-AGT)

- **R-AGT-01:** the agent reaches data only through the backend's API, with no file access of its own. It uses the database only to save its own progress, with no SQL of its own (FR-AGT-02, AP-2, SEC-13).
- **R-AGT-02:** each tool is named after the operation it calls, and the claim's own tools stay bound to the run's claim (FR-AGT-04, ADR-07 (a)). What a run reports about a claim comes from the backend's record, never from the claim agent's words (FR-AGT-15).
- **R-AGT-03:** the limit of 30 model calls stays in place (FR-AGT-12), and every message, tool call and tool result is recorded as a step during the run (FR-AGT-05).
- **R-AGT-04:** the agent's context holds only its instructions and its own tool results, including the sections of the wording and the manual it read (SEC-04). The instructions hold neither whole document (FR-AGT-10), and nothing from `data/evals/` reaches the context (SEC-03).
- **R-AGT-05:** a change to the agent's instructions or its model comes with a scoring run against the targets (section 6.3).

### 3.5 Security and privacy (R-SEC)

- **R-SEC-01:** in the product, only `backend/evaluations.py` reads `data/evals/`, as the store is seeded, and queries the labels. No handler's decision reaches the claim agent, its prompts or its steps, and the improver sees nothing of the held-out set but its scores. Only the operations that `docs/specs/security.md` lists return a decision or a score, and `agent/improver_client.py` is the only way from the agent's code to the scores (SEC-03, VC-53, VC-89, VC-106, VC-109). `scoring/` reads `data/evals/` outside the product.
- **R-SEC-02:** no secret, key, token, `.env` file or private key is committed, logged, recorded as a step or returned by the API (SEC-09).
- **R-SEC-03:** a claim's story and documents are treated as untrusted. The payment controls hold whatever they say (SEC-06).
- **R-SEC-04:** every request field is validated, and a malformed request changes nothing (SEC-10). A value the model writes is untrusted too. A tool that puts one in a path, a query or a command is tested with values that try to lead elsewhere.
- **R-SEC-05:** the servers listen on localhost only (SEC-11). Nothing new listens on another address or opens a port.
- **R-SEC-06:** no personal detail beyond the customer's name leaves the backend (SEC-07, section 8.4).
- **R-SEC-07:** no new dependency, external service or outbound network call without a recorded decision. Each new dependency is pinned in the lockfile.
- **R-SEC-08:** no security control is weakened: no rule turned off, no check skipped, no permission widened.

### 3.6 Tests (R-TEST)

- **R-TEST-01:** every behavior the change adds or alters has a test that would fail without it. A fix comes with a test that reproduces the defect.
- **R-TEST-02:** tests never call a model. They use a stub model (`docs/PROCESS.md`).
- **R-TEST-03:** coverage stays at 80% or more in Python and TypeScript. No threshold is lowered, no rule is turned off and no file is excluded to get a green run.
- **R-TEST-04:** each verification case the plan names for the work exists and passes (the area files' verification cases, and `docs/specs/quality.md`).
- **R-TEST-05:** tests are deterministic. A race is tested by forcing the interleaving, never with sleeps or retries that hide a failure.
- **R-TEST-06:** no test is skipped, marked to fail, or weakened to pass without a recorded reason.

### 3.7 Code quality (R-CODE)

- **R-CODE-01:** the code follows `docs/CODE_STANDARDS.md`: simple, commented only when needed, not overly defensive, strict TypeScript with no `any`, and always `uv run`.
- **R-CODE-02:** it follows the stack in `docs/TECH_STACK.md`. A new framework, ORM or service is a scope change (R-SCOPE-04).
- **R-CODE-03:** it works on Windows and macOS. Package scripts are `uv run` commands or `.mjs` files (NFR-PORT-01). Every process that prints a claim's or an error's words prints them in UTF-8.
- **R-CODE-04:** no dead code, debugging output or commented-out code is left behind.

### 3.8 Dashboard (R-UI)

- **R-UI-01:** the screens follow `docs/BRAND.md` in light and dark mode, and money shows as US dollars to the cent.
- **R-UI-02:** no page offers a way to edit the instructions directly (FR-UI-05), and an action a handler may not take says why (FR-UI-04).
- **R-UI-03:** the ESLint accessibility rules pass, and sign-off still works from the keyboard (NFR-A11Y-01).

### 3.9 Documents (R-DOC)

- **R-DOC-01:** `docs/STATUS.md` says what's built and how to run it after the change (OPS-05).
- **R-DOC-02:** where the change makes the specification untrue, the change itself updates `docs/SPEC.md` and the affected area files (R-SCOPE-07), with the engineer's approval, since they're protected paths.
- **R-DOC-03:** a change to the containers, their integrations or a trust boundary updates `docs/architecture/high-level-architecture.md`.
- **R-DOC-04:** a new command, failure mode or recovery step is in the runbook in `docs/STATUS.md`.

### 3.10 Process and repository (R-PROC)

- **R-PROC-01:** every commit went through the pre-commit hook. A hook can be skipped, so the reviewer reruns the checks (section 9).
- **R-PROC-02:** commit messages say what changed and why. Each commit builds and passes on its own where the plan expects per-phase commits.
- **R-PROC-03:** these paths change only with their owner's approval, recorded in the plan or on the pull request:

  | Path | Owner |
  | --- | --- |
  | `docs/changes/<branch name>/intent.md` | Whoever at UnderCover asked for the change. Once the change is merged, its folder isn't changed again |
  | `docs/SPEC.md`, `docs/specs/` | Forward deployed engineer |
  | `docs/REVIEW.md`, `.claude/agents/` | Forward deployed engineer |
  | `data/` | UnderCover (business data) |
  | `backend/instructions/` | Forward deployed engineer, through the build that improves the instructions |
  | `pyproject.toml`, `package.json`, `uv.lock`, `package-lock.json`, `lefthook.yml`, `.python-version`, `.nvmrc` | Forward deployed engineer |
  | `labs/`, `guides/`, `setup/`, `community_contributions/` | The course |

- **R-PROC-04:** the agent never pushes, and never uses `git commit --no-verify` (`docs/PROCESS.md`).

## 4. How to classify a finding

### 4.1 Severity

| Severity | Meaning | Effect on the verdict |
| --- | --- | --- |
| **S0: Blocker** | One of the release blockers in section 5 | The verdict is Blocked. Only the approver for that area can waive it, in writing (section 7.2) |
| **S1: Major** | A defect, a missing test for changed behavior, a requirement not met, or a document left wrong, that isn't a release blocker | The verdict is Changes requested. The author fixes it, or the engineer waives it in writing |
| **S2: Minor** | A real weakness that doesn't change behavior: a confusing name, a missing edge-case test for unchanged code, or a standards slip | Doesn't block. Fix it in the change or record it as a follow-up |
| **S3: Nit** | Style or wording, with no effect on correctness | Doesn't block, and needs no follow-up |
| **Question** | The reviewer can't tell whether something is right without the author's or the engineer's answer | The verdict waits for the answer if it could be S0 or S1 |

Severity reflects the worst plausible outcome, not how much effort the fix takes. When in doubt between two severities, choose the higher one and say why.

### 4.2 Confidence

Every finding says how sure the reviewer is:

- **Confirmed:** reproduced by running a command, a test or a request, with the output quoted.
- **Probable:** read from the code with a concrete failure scenario, but not reproduced.
- **Possible:** a concern the reviewer couldn't confirm or rule out.

An S0 or S1 finding is Confirmed or Probable. A Possible concern is raised as a Question.

### 4.3 What a finding records

| Field | Content |
| --- | --- |
| ID | `F-<n>`, numbered within the review |
| Severity and confidence | Section 4.1 and 4.2 |
| Check | The section 3 or section 5 ID it breaks, such as R-RULE-01 or RB-03 |
| Requirement | The SPEC or plan ID it traces to, if any |
| Where | `path:line`, or the commit |
| What's wrong | One or two sentences |
| Failure scenario | The inputs or state, and the wrong result |
| Evidence | The command and its output, or the lines of code |
| Fix | What would resolve it, without rewriting the change |

## 5. Release blockers

A change can't be approved while any of these holds, whatever else is true:

| ID | Release blocker |
| --- | --- |
| RB-01 | A check in section 9 fails on the change's head commit, or the reviewer couldn't run it there |
| RB-02 | A business rule can be bypassed: a held payout paid, a claim paid twice or the wrong amount, a second decision, or a move outside the claim states in `docs/specs/claims.md` |
| RB-03 | A handler's decision from `data/evals/` reaches the claim agent, its prompts or its steps, or the improver sees anything of the held-out set but its scores. Or an API operation that `docs/specs/security.md` doesn't list returns a decision or a score, or code outside `backend/evaluations.py` and `scoring/` reads `data/evals/` or queries the labels |
| RB-04 | A secret, key, token, `.env` file or private key is committed, logged, recorded or returned |
| RB-05 | A coverage threshold lowered, a lint or type rule turned off, a test skipped or weakened, or a file excluded, to get a green run |
| RB-06 | A high or critical vulnerability that `npm audit` reports in a dependency (section 9), with no recorded waiver |
| RB-07 | A test calls a real model, or a check depends on a network service other than the one it tests |
| RB-08 | A protected path (R-PROC-03) changed without its owner's recorded approval |
| RB-09 | Something built that is [PROPOSED], [OPEN], declined, or outside the plan's scope, without a recorded approval |
| RB-10 | A request that can reach the backend through its API gets a 500 |
| RB-11 | The change claims a test result, a score or a measurement that the reviewer can't reproduce |
| RB-12 | A server listens beyond localhost, or a new outbound connection, with no recorded decision |
| RB-13 | The lockfiles don't match the manifests, or a dependency isn't pinned |
| RB-14 | A change to the agent's instructions or model with no scoring run, or with a score below a target and no shortfall accepted in writing by the head of claims operations. This covers version 1 as seeded. A version that a round keeps is covered by the round's rule |

## 6. Evidence required before approval

The author gathers this evidence on the pull request or in its plan. The reviewer verifies each item itself and doesn't accept a claim without it.

### 6.1 Every change

| ID | Evidence |
| --- | --- |
| E-01 | The head commit's SHA, and the output of `npm run check` on that SHA, which the reviewer reproduces with the other checks in section 9 |
| E-02 | The counts from `npm run check`: pytest, vitest and Playwright tests, and the Python and TypeScript coverage, with no test skipped |
| E-03 | A traceability table: each requirement or plan task the change addresses, and the test or check that proves it |
| E-04 | The plan's criteria for the work ticked, each with its evidence |
| E-05 | `docs/STATUS.md` updated, and the architecture document if R-DOC-03 applies |
| E-06 | The list of protected paths changed, if any, with each owner's approval |

### 6.2 By kind of change

| Kind of change | Additional evidence |
| --- | --- |
| A business rule or the claim lifecycle | The negative cases: each refusal tested with its status code, and the store unchanged afterwards |
| A security control | The attack it stops, as a test that fails without the control |
| An API operation | The OpenAPI diff, the API rules test, and the dashboard contract test |
| The dashboard | The vitest and Playwright tests for the page, in light and dark mode |
| A fix | The test that reproduced the defect before the fix |
| A concurrency change | A test that forces the interleaving and shows one change, and a 409 or an unchanged claim for the other request |
| A new dependency | The decision that approved it, its pinned version in the lockfile, and `npm audit` passing for a Node dependency |

### 6.3 The agent's behavior

A change to `backend/instructions/`, the agent's tools, its model or its harness needs a live run, which costs money and needs the engineer's approval first:

- A dispatch of the freshly seeded queue, with its cost, its time and its lines from the service's console output.
- `uv run -m scoring`, with its headline against the targets in NFR-QUAL-01, and an evaluation of the held-out claims once the change is finished (FR-EVAL-05).
- No claim left in progress, and every approval over the limit waiting for sign-off.

## 7. Verdicts

### 7.1 The three verdicts

| Verdict | When |
| --- | --- |
| **Approve** | No open S0 or S1 finding, every piece of evidence in section 6 verified, and every check in section 9 passed on the head commit |
| **Changes requested** | An open S1 finding or Question, or missing evidence, and no S0 |
| **Blocked** | An open S0 finding |

An approval is for one commit. Any new commit makes it stale, and the change is reviewed again. The verdict is advice to the forward deployed engineer, who alone merges.

### 7.2 Waivers

- An S1 finding can be waived by the forward deployed engineer, in writing on the pull request, with the reason and the follow-up.
- An S0 finding can be waived only by the approver for its area in `docs/specs/governance.md`, in writing, with the reason, the risk accepted and an expiry. RB-02, RB-03 and RB-04 can't be waived.
- A reviewer never waives anything, and never lowers a severity because a waiver is likely.

## 8. The review report

The review agent returns its report in this form. The author pastes it into the pull request.

```markdown
## Review: <branch or pull request>, at <head SHA>

**Verdict:** Approve | Changes requested | Blocked
**Base:** <base ref and SHA>. **Plan:** <plan file and task IDs>. **Checks:** <the section 9 results, or which couldn't run>

### Summary
<Two or three sentences: what the change does, and the main reason for the verdict.>

### Release blockers
<Each RB-xx in section 5: "clear", or the finding that breaks it.>

### Findings
| ID | Severity | Confidence | Check | Where | Finding |
| --- | --- | --- | --- | --- | --- |

<Then each S0 and S1 finding in full, with the fields in section 4.3.>

### Evidence
| ID | Status | Where verified |
| --- | --- | --- |
<E-01 to E-06, and any from 6.2 and 6.3: verified, missing, or not applicable with the reason.>

### Traceability
| Requirement or task | Test or check | Status |
| --- | --- | --- |

### Not reviewed
<Anything the reviewer couldn't inspect or run, and why.>
```

## 9. The checks the reviewer runs

The reviewer runs these from the repository root, with the head commit checked out and `git status --porcelain` empty. They need nothing beyond the project's own tools, and none of them changes a tracked file.

| Check | Command | Passes when | Blocker if it fails |
| --- | --- | --- | --- |
| Every automated check | `npm run check` | It exits 0: ruff, pyright, pytest at 80%, Prettier, ESLint, tsc, vitest at 80%, and Playwright | RB-01 |
| Answer-key isolation | `git grep -n -i 'evals' -- backend agent dashboard/src e2e ':(exclude)backend/tests' ':(exclude)agent/tests' ':(exclude)backend/evaluations.py'` | It prints nothing, so in the product only `backend/evaluations.py` refers to `data/evals/` | RB-03 |
| No tracked secrets or databases | `git ls-files \| grep -E '(^\|/)\.env($\|\.)\|\.(pem\|key\|db\|sqlite\|sqlite3)$' \| grep -vE '\.env\.example$'` | It prints nothing | RB-04 |
| Coverage thresholds | `grep -E '^fail_under' pyproject.toml` and `grep -E 'statements:' dashboard/vite.config.ts` | Both are still 80 or more | RB-05 |
| Protected paths | `git diff --name-only <base>...<head>`, compared with R-PROC-03 | Each protected path changed has its owner's recorded approval | RB-08 |
| Python lockfile | `uv lock --check` | `uv.lock` matches `pyproject.toml` | RB-13 |
| Node lockfile | `npm ls --all` | It exits 0, so `node_modules` matches `package.json` and `package-lock.json` | RB-13 |
| Node vulnerabilities | `npm audit --audit-level=high` | It exits 0 | RB-06 |

Without CI, these checks run on the reviewer's machine only. Nothing reruns them on a clean machine or on macOS, no tool scans the diff or the history for secrets, and nothing audits the Python dependencies for known vulnerabilities. The reviewer reads the diff for secrets under R-SEC-02, and reports anything it couldn't run under "Not reviewed".
