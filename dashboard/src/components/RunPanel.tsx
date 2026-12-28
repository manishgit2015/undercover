import { Link } from "react-router";
import { api, type Dispatch } from "../api";
import { cost, dateTime, duration } from "../format";
import { REFRESH_MS, useLoad } from "../useLoad";
import { DecisionChip, RunChip, StatusChip } from "./Chips";
import { Message } from "./Message";
import { StartForm } from "./StartForm";
import { SummaryView } from "./SummaryView";
import { VersionLink } from "./VersionLink";

export function RunPanel() {
  const {
    data: run,
    error,
    reload,
  } = useLoad(api.getLatestDispatch, REFRESH_MS);

  return (
    <section className="panel run" aria-labelledby="run-title">
      <div className="run-heading">
        <h2 id="run-title">Latest dispatch</h2>
        {run && <RunChip status={run.status} />}
      </div>
      <StartForm
        action="Start a dispatch"
        start={api.startDispatch}
        onStarted={reload}
      />
      {run === undefined && <Message error={error} />}
      {run === null && (
        <>
          <p className="muted">No dispatch yet.</p>
          <p className="muted">
            Start one to have the agent work every waiting claim.
          </p>
        </>
      )}
      {run && <RunDetails run={run} />}
    </section>
  );
}

function RunDetails({ run }: Readonly<{ run: Dispatch }>) {
  return (
    <>
      <dl className="facts">
        <div>
          <dt>Started</dt>
          <dd>{dateTime(run.started_at)}</dd>
        </div>
        <div>
          <dt>Claim agents at once</dt>
          <dd className="mono">{run.agents}</dd>
        </div>
        <div>
          <dt>Configuration</dt>
          <dd>
            <VersionLink version={run.version} />
          </dd>
        </div>
        <div>
          <dt>Model</dt>
          <dd>
            <span className="mono">{run.model}</span>, reasoning effort{" "}
            {run.reasoning_effort}
          </dd>
        </div>
        <div>
          <dt>Model cost</dt>
          <dd className="mono">{cost(run.cost)}</dd>
        </div>
        {run.seconds !== null && (
          <div>
            <dt>Time</dt>
            <dd className="mono">{duration(run.seconds)}</dd>
          </div>
        )}
      </dl>
      {run.status !== "running" && <SummaryView summary={run.summary} />}
      {run.claims.length > 0 && <RunClaims run={run} />}
    </>
  );
}

function RunClaims({ run }: Readonly<{ run: Dispatch }>) {
  return (
    <>
      <h3>Claims</h3>
      <ul className="run-claims" aria-label="The dispatch's claims">
        {run.claims.map((claim) => (
          <li key={claim.claim_id}>
            <Link className="mono" to={`/claims/${claim.claim_id}`}>
              {claim.claim_id}
            </Link>
            {claim.status === "decided" && claim.decision ? (
              <DecisionChip decision={claim.decision} />
            ) : (
              <StatusChip status={claim.status} />
            )}
            {claim.seconds !== null && (
              <span className="muted small mono">
                {cost(claim.cost)}, {duration(claim.seconds)}
              </span>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
