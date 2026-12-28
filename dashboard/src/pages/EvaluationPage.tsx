import { type ReactNode, useCallback } from "react";
import { Link, useParams } from "react-router";
import {
  ApiError,
  api,
  type DecisionKind,
  type Evaluation,
  type EvaluationClaim,
  type Grade,
  type Measures,
} from "../api";
import {
  DecisionChip,
  GradeChip,
  ResultChip,
  RunChip,
  StatusChip,
} from "../components/Chips";
import { Message } from "../components/Message";
import { NotFound } from "../components/NotFound";
import { PageHeader } from "../components/PageHeader";
import { VersionLink } from "../components/VersionLink";
import {
  claimsWorked,
  cost,
  dateTime,
  duration,
  grade,
  money,
  percent,
} from "../format";
import { REFRESH_MS, useLoad } from "../useLoad";

const parent = { to: "/scoreboard", name: "Scoreboard" };

export function EvaluationPage() {
  const { runId = "" } = useParams();
  const load = useCallback(() => api.getEvaluation(runId), [runId]);
  const { data: evaluation, error } = useLoad(load, REFRESH_MS);
  if (!evaluation) {
    if (error instanceof ApiError && error.status === 404)
      return (
        <NotFound
          what="Evaluation"
          parent={{ ...parent, name: "the scoreboard" }}
        />
      );
    return <Message error={error} />;
  }

  return (
    <>
      <PageHeader
        title={`Evaluation ${String(evaluation.run_id)}`}
        parent={parent}
        chip={<RunChip status={evaluation.status} />}
      >
        How the agent decided and explained copies of claims our handlers have
        already decided.
      </PageHeader>
      <Results evaluation={evaluation} />
      <ClaimTable evaluation={evaluation} />
    </>
  );
}

function Results({ evaluation }: Readonly<{ evaluation: Evaluation }>) {
  const { measures } = evaluation;
  const facts: [string, ReactNode][] = [
    ...(measures ? scores(measures, evaluation.seconds) : []),
    ["Claims", claimsWorked(evaluation)],
    ["Started", dateTime(evaluation.started_at)],
    ["Claim agents at once", String(evaluation.agents)],
    [
      "Configuration",
      <VersionLink key="version" version={evaluation.version} />,
    ],
    ["Model", evaluation.model],
    ["Reasoning effort", evaluation.reasoning_effort],
    ["Model cost", cost(evaluation.cost)],
    ["Judge's cost", cost(evaluation.judge_cost)],
  ];
  return (
    <section className="panel run" aria-labelledby="results-title">
      <h2 id="results-title">Results</h2>
      <dl className="facts">
        {facts.map(([title, value]) => (
          <div key={title}>
            <dt>{title}</dt>
            <dd className={isNumber(value) ? "mono" : undefined}>{value}</dd>
          </div>
        ))}
      </dl>
      {evaluation.status === "stopped" && (
        <p>This evaluation stopped partway, so it has no scores.</p>
      )}
      {evaluation.status === "running" && (
        <p>The scores appear when it finishes.</p>
      )}
    </section>
  );
}

// A count, a share, an amount or a time, such as 25, 88%, $0.0011 and 20 s.
const isNumber = (value: ReactNode) =>
  typeof value === "string" && /^\$?\d/.test(value);

function scores(
  measures: Measures,
  seconds: number | null,
): [string, string][] {
  return [
    ["Decision accuracy", percent(measures.decision_accuracy)],
    ["Accuracy, payout within $1", percent(measures.accuracy)],
    ["Cost of mistakes", money(measures.mistake_cost)],
    ["Straight through", percent(measures.straight_through)],
    ["Average grade, of 3", grade(measures.grade)],
    ["Model cost per claim", cost(measures.cost_per_claim)],
    ["Time per claim", duration(measures.seconds_per_claim)],
    ["Time for the whole run", duration(seconds)],
  ];
}

function ClaimTable({ evaluation }: Readonly<{ evaluation: Evaluation }>) {
  const finished = evaluation.status === "finished";
  return (
    <section className="panel" aria-labelledby="claims-title">
      <h2 id="claims-title">Claims</h2>
      <div className="table-scroll">
        <table className="table" aria-label="The evaluation's claims">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Result</th>
              <th>Handler</th>
              <th>Agent</th>
              <th>The agent's reason</th>
              <th>Explanation</th>
              <th className="num">Cost of mistake</th>
              <th className="num">Model cost</th>
              <th className="num">Time</th>
            </tr>
          </thead>
          <tbody>
            {evaluation.claims.map((claim) => (
              <ClaimRow
                key={claim.claim_id}
                claim={claim}
                scored={finished || claim.decision !== null}
                finished={finished}
              />
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

// A claim the agent hasn't decided is scored only once the evaluation finishes.
function ClaimRow({
  claim,
  scored,
  finished,
}: Readonly<{ claim: EvaluationClaim; scored: boolean; finished: boolean }>) {
  return (
    <tr>
      <td className="nowrap">
        <Link className="mono" to={`/claims/${claim.claim_id}`}>
          {claim.claim_id}
        </Link>
      </td>
      <td>{scored && <ResultChip claim={claim} />}</td>
      <td>
        <Answer
          decision={claim.handler_decision}
          payout={claim.handler_payout}
        />
      </td>
      <td>
        {claim.decision ? (
          <Answer decision={claim.decision} payout={claim.payout ?? 0} />
        ) : (
          <>
            <StatusChip status={claim.status} />
            {scored && (
              <span className="muted small"> Counts as a referral</span>
            )}
          </>
        )}
      </td>
      <td className="reason-cell">{claim.reason}</td>
      <td className="nowrap">
        {finished && <Explanation grade={claim.grade} />}
      </td>
      <td className="num mono">
        {scored && claim.mistake_cost > 0 && money(claim.mistake_cost)}
      </td>
      <td className="num mono">{claim.seconds !== null && cost(claim.cost)}</td>
      <td className="num mono">
        {claim.seconds !== null && duration(claim.seconds)}
      </td>
    </tr>
  );
}

// How the judge graded the agent's reason against the handler's, with its two checks.
function Explanation({ grade: graded }: Readonly<{ grade: Grade | null }>) {
  if (!graded) return <span className="muted small">Not graded</span>;
  const yes = (likely: number) => (likely >= 0.5 ? "yes" : "no");
  return (
    <>
      <GradeChip letter={graded.letter} />{" "}
      <span className="mono">{grade(graded.score)}</span>
      <br />
      <span className="muted small">
        Same grounds: {yes(graded.same_grounds)}
        <br />
        Same section: {yes(graded.same_section)}
      </span>
    </>
  );
}

function Answer({
  decision,
  payout,
}: Readonly<{ decision: DecisionKind; payout: number }>) {
  return (
    <>
      <DecisionChip decision={decision} />
      {decision === "approve" && (
        <span className="mono nowrap"> {money(payout)}</span>
      )}
    </>
  );
}
