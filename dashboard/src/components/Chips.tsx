import type {
  ConfigurationVersion,
  DecisionKind,
  EvaluationClaim,
  Grade,
  RunStatus,
  Status,
} from "../api";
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

export function GradeChip({ letter }: Readonly<{ letter: Grade["letter"] }>) {
  return <span className={`chip grade-${letter}`}>{letter}</span>;
}

export function VersionChip({
  version,
}: Readonly<{ version: ConfigurationVersion }>) {
  const [kind, words] = versionState(version);
  return <span className={`chip version-${kind}`}>{words}</span>;
}

function versionState(version: ConfigurationVersion): [string, string] {
  if (version.current) return ["current", "Current"];
  if (version.kept === null) return ["testing", "Being tested"];
  return version.kept
    ? ["kept", "Kept earlier"]
    : ["rolled-back", "Rolled back"];
}
