import type { DecisionKind, EvaluationClaim, RunStatus, Status } from "../api";
import { decisionLabels, runLabels, statusLabels } from "../format";

export function StatusChip({ status }: Readonly<{ status: Status }>) {
  return (
    <span className={`chip status-${status}`}>{statusLabels[status]}</span>
  );
}

export function DecisionChip({
  decision,
}: Readonly<{ decision: DecisionKind }>) {
  return (
    <span className={`chip decision-${decision}`}>
      {decisionLabels[decision]}
    </span>
  );
}

export function RunChip({ status }: Readonly<{ status: RunStatus }>) {
  return <span className={`chip run-${status}`}>{runLabels[status]}</span>;
}

// How the agent's decision compares with the handler's.
export function ResultChip({ claim }: Readonly<{ claim: EvaluationClaim }>) {
  if (claim.right) return <span className="chip result-right">Right</span>;
  if (claim.decision_right)
    return <span className="chip result-payout">Wrong payout</span>;
  return <span className="chip result-wrong">Wrong decision</span>;
}
