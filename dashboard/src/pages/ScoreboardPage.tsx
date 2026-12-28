import { Link } from "react-router";
import { api, type EvaluationSummary } from "../api";
import { RunChip } from "../components/Chips";
import { EvaluationForm } from "../components/EvaluationForm";
import { Message } from "../components/Message";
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

export function ScoreboardPage() {
  const {
    data: evaluations,
    error,
    reload,
  } = useLoad(api.listEvaluations, REFRESH_MS);

  return (
    <>
      <PageHeader title="Scoreboard">
        How the agent does on copies of claims our handlers have already
        decided. The queue isn't touched.
      </PageHeader>
      <section className="panel" aria-labelledby="evaluations-title">
        <h2 id="evaluations-title">Evaluations</h2>
        <EvaluationForm onStarted={reload} />
        {!evaluations && <Message error={error} />}
        {evaluations?.length === 0 && (
          <>
            <p className="muted">No evaluation yet.</p>
            <p className="muted">
              Start one to see how the current configuration does.
            </p>
          </>
        )}
        {evaluations && evaluations.length > 0 && (
          <EvaluationTable evaluations={evaluations} />
        )}
      </section>
    </>
  );
}

function EvaluationTable({
  evaluations,
}: Readonly<{ evaluations: EvaluationSummary[] }>) {
  return (
    <>
      <div className="table-scroll">
        <table className="table scoreboard" aria-label="Evaluations">
          <thead>
            <tr>
              <th>Evaluation</th>
              <th>Claims</th>
              <th className="num">Agents at once</th>
              <th>Configuration</th>
              <th>Status</th>
              <th className="num">Decision accuracy</th>
              <th className="num">Accuracy</th>
              <th className="num">Cost of mistakes</th>
              <th className="num">Straight through</th>
              <th className="num">Grade, of 3</th>
              <th className="num">Model cost per claim</th>
              <th className="num">Time per claim</th>
              <th className="num">Whole run</th>
            </tr>
          </thead>
          <tbody>
            {evaluations.map((evaluation) => (
              <EvaluationRow key={evaluation.run_id} evaluation={evaluation} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small table-note">
        Decision accuracy is the share of claims where the agent's decision
        matches the handler's. For accuracy, the payout must be within $1 too.
        Straight through is the share the agent didn't refer. The grade is how
        well the agent explained its decisions against the handlers' reasons,
        from 0 for an F to 3 for an A. Cost and time per claim leave out claims
        with none recorded. The held-out set is 25 claims that aren't in the
        queue, and whose answers the improver never sees.
      </p>
    </>
  );
}

function EvaluationRow({
  evaluation,
}: Readonly<{ evaluation: EvaluationSummary }>) {
  const { measures } = evaluation;
  const scores = measures && [
    percent(measures.decision_accuracy),
    percent(measures.accuracy),
    money(measures.mistake_cost),
    percent(measures.straight_through),
    grade(measures.grade),
    cost(measures.cost_per_claim),
    duration(measures.seconds_per_claim),
    duration(evaluation.seconds),
  ];
  return (
    <tr>
      <td>
        <Link
          className="nowrap"
          to={`/scoreboard/${String(evaluation.run_id)}`}
        >
          Evaluation {evaluation.run_id}
        </Link>
        <br />
        <span className="muted small">{dateTime(evaluation.started_at)}</span>
      </td>
      <td>{claimsWorked(evaluation)}</td>
      <td className="num mono">{evaluation.agents}</td>
      <td>
        <VersionLink version={evaluation.version} />
        <br />
        <span className="muted small">
          <span className="mono">{evaluation.model}</span>,{" "}
          {evaluation.reasoning_effort} reasoning effort
        </span>
      </td>
      <td>
        <RunChip status={evaluation.status} />
      </td>
      {scores ? (
        scores.map((value, position) => (
          <td className="num mono" key={position}>
            {value}
          </td>
        ))
      ) : (
        <td className="muted" colSpan={8}>
          {evaluation.status === "stopped"
            ? "Stopped partway, so it has no scores"
            : "Scored when it finishes"}
        </td>
      )}
    </tr>
  );
}
