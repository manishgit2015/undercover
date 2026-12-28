import { api, type ConfigurationVersion, type VersionScores } from "../api";
import { VersionChip } from "../components/Chips";
import { Message } from "../components/Message";
import { PageHeader } from "../components/PageHeader";
import { VersionFacts } from "../components/VersionFacts";
import { VersionLink } from "../components/VersionLink";
import { dateTime, grade, percent } from "../format";
import { useLoad } from "../useLoad";

async function loadPage() {
  const [versions, scores] = await Promise.all([
    api.listConfigurations(),
    api.listVersionScores(),
  ]);
  return { versions, scores };
}

export function ConfigurationPage() {
  const { data, error } = useLoad(loadPage);
  const current = data?.versions.find((version) => version.current);
  return (
    <>
      <PageHeader title="Configuration">
        What the claim agent works from: its instructions, its model and how
        hard the model thinks. They change only when a handler approves a change
        and it scores better on claims the agent hasn't learned from.
      </PageHeader>
      {data && current ? (
        <div className="stack">
          <CurrentVersion version={current} />
          <Versions versions={data.versions} scores={data.scores} />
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
  scores,
}: Readonly<{ versions: ConfigurationVersion[]; scores: VersionScores[] }>) {
  const heldOut = (version: number) =>
    scores.find((found) => found.version === version)?.held_out;
  return (
    <section className="panel" aria-labelledby="versions-title">
      <h2 id="versions-title">Every version</h2>
      <p className="panel-lead">
        Open a version to see what it changed from the one it was made from. Its
        scores are averages of its evaluations in improvement rounds, on the
        claims the improver never sees.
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
              <th className="num">Held-out accuracy</th>
              <th className="num">Held-out grade, of 3</th>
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
                <td className="mono nowrap">{version.model}</td>
                <td>{version.reasoning_effort}</td>
                <HeldOutScores scores={heldOut(version.version)} />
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

function HeldOutScores({
  scores,
}: Readonly<{ scores?: VersionScores["held_out"] }>) {
  if (!scores)
    return (
      <td className="num muted" colSpan={2}>
        Not scored in a round
      </td>
    );
  return (
    <>
      <td className="num mono">{percent(scores.accuracy)}</td>
      <td className="num mono">{grade(scores.grade)}</td>
    </>
  );
}
