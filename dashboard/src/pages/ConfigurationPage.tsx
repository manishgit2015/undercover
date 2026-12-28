import { api, type ConfigurationVersion } from "../api";
import { VersionChip } from "../components/Chips";
import { Message } from "../components/Message";
import { PageHeader } from "../components/PageHeader";
import { VersionFacts } from "../components/VersionFacts";
import { VersionLink } from "../components/VersionLink";
import { dateTime } from "../format";
import { useLoad } from "../useLoad";

export function ConfigurationPage() {
  const { data: versions, error } = useLoad(api.listConfigurations);
  const current = versions?.find((version) => version.current);
  return (
    <>
      <PageHeader title="Configuration">
        What the claim agent works from: its instructions, its model and how
        hard the model thinks. They change only when a handler approves a change
        and it scores better on claims the agent hasn't learned from.
      </PageHeader>
      {versions && current ? (
        <div className="stack">
          <CurrentVersion version={current} />
          <Versions versions={versions} />
        </div>
      ) : (
        <Message error={error} />
      )}
    </>
  );
}

function CurrentVersion({
  version,
}: Readonly<{ version: ConfigurationVersion }>) {
  return (
    <section className="panel" aria-labelledby="current-title">
      <h2 id="current-title">In use now: version {version.version}</h2>
      <VersionFacts version={version} />
      <h3>Instructions</h3>
      <pre className="instructions scroll-box">{version.instructions}</pre>
    </section>
  );
}

function Versions({
  versions,
}: Readonly<{ versions: ConfigurationVersion[] }>) {
  return (
    <section className="panel" aria-labelledby="versions-title">
      <h2 id="versions-title">Every version</h2>
      <p className="panel-lead">
        Open a version to see what it changed from the one it was made from.
      </p>
      <div className="table-scroll">
        <table className="table" aria-label="Versions">
          <thead>
            <tr>
              <th>Version</th>
              <th>Status</th>
              <th>Reason</th>
              <th>Model</th>
              <th>Reasoning effort</th>
              <th>Approved</th>
            </tr>
          </thead>
          <tbody>
            {versions.map((version) => (
              <tr key={version.version}>
                <td>
                  <VersionLink version={version.version} />
                </td>
                <td>
                  <VersionChip version={version} />
                </td>
                <td className="reason-cell">{version.reason}</td>
                <td className="mono">{version.model}</td>
                <td>{version.reasoning_effort}</td>
                <td>
                  {version.approved_by && version.approved_at ? (
                    <>
                      {version.approved_by}
                      <br />
                      <span className="muted small">
                        {dateTime(version.approved_at)}
                      </span>
                    </>
                  ) : (
                    <span className="muted">The first version</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
