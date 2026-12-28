import type { ConfigurationVersion } from "../api";
import { dateTime } from "../format";

export function VersionFacts({
  version,
}: Readonly<{ version: ConfigurationVersion }>) {
  return (
    <dl className="facts">
      <div>
        <dt>Model</dt>
        <dd className="mono">{version.model}</dd>
      </div>
      <div>
        <dt>Reasoning effort</dt>
        <dd>{version.reasoning_effort}</dd>
      </div>
      {version.approved_by && version.approved_at && (
        <div>
          <dt>Approved</dt>
          <dd>
            {version.approved_by}, {dateTime(version.approved_at)}
          </dd>
        </div>
      )}
      <div className="wide">
        <dt>Reason</dt>
        <dd className="prose">{version.reason}</dd>
      </div>
    </dl>
  );
}
