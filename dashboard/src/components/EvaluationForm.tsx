import { useState } from "react";
import { api, type ClaimSet } from "../api";
import { claimSetLabels } from "../format";
import { StartForm } from "./StartForm";

const claimSets: ClaimSet[] = ["evaluation", "held_out"];

export function EvaluationForm({
  onStarted,
}: Readonly<{ onStarted: () => void }>) {
  const [claimSet, setClaimSet] = useState<ClaimSet>("evaluation");
  const [tiny, setTiny] = useState(false);

  return (
    <StartForm
      action="Start an evaluation"
      start={(agents) => api.startEvaluation(agents, claimSet, tiny)}
      onStarted={onStarted}
    >
      <label>
        Claims
        <select
          value={claimSet}
          onChange={(event) => {
            setClaimSet(event.target.value as ClaimSet);
          }}
        >
          {claimSets.map((name) => (
            <option key={name} value={name}>
              {claimSetLabels[name]}
            </option>
          ))}
        </select>
      </label>
      <label>
        How many
        <select
          value={tiny ? "tiny" : "all"}
          onChange={(event) => {
            setTiny(event.target.value === "tiny");
          }}
        >
          <option value="all">All 25</option>
          <option value="tiny">The tiny five</option>
        </select>
      </label>
    </StartForm>
  );
}
