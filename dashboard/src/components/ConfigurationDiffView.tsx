import type { ConfigurationDiff } from "../api";
import { Diff } from "./Diff";

// What a version changes: the model, the reasoning effort and the instructions.
export function ConfigurationDiffView({
  diff,
}: Readonly<{ diff: ConfigurationDiff }>) {
  return (
    <>
      <dl className="facts">
        <Change
          title="Model"
          before={diff.model_before}
          after={diff.model_after}
        />
        <Change
          title="Reasoning effort"
          before={diff.reasoning_effort_before}
          after={diff.reasoning_effort_after}
        />
      </dl>
      <Diff label="Changes to the instructions" lines={diff.lines} />
    </>
  );
}

function Change({
  title,
  before,
  after,
}: Readonly<{ title: string; before: string; after: string }>) {
  return (
    <div>
      <dt>{title}</dt>
      <dd className="mono">
        {before === after ? `${after}, no change` : `${before} to ${after}`}
      </dd>
    </div>
  );
}
