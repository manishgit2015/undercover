import { api, type Run } from "../api";
import { dateTime } from "../format";
import { REFRESH_MS, useLoad } from "../useLoad";
import { RunChip, TodoChip } from "./Chips";
import { Message } from "./Message";

export function RunPanel() {
  const { data: run, error } = useLoad(api.getLatestRun, REFRESH_MS);

  return (
    <section className="panel run" aria-labelledby="run-title">
      <div className="run-heading">
        <h2 id="run-title">Current run</h2>
        {run && <RunChip status={run.status} />}
      </div>
      {run === undefined && <Message error={error} />}
      {run === null && (
        <p className="muted">
          No run yet. Start one with{" "}
          <code className="mono">uv run -m agent</code>.
        </p>
      )}
      {run && <RunDetails run={run} />}
    </section>
  );
}

function RunDetails({ run }: Readonly<{ run: Run }>) {
  const done = run.todos.filter((todo) => todo.status === "done").length;
  return (
    <>
      <dl className="facts">
        <div>
          <dt>Started</dt>
          <dd>{dateTime(run.started_at)}</dd>
        </div>
        {run.finished_at && (
          <div>
            <dt>Ended</dt>
            <dd>{dateTime(run.finished_at)}</dd>
          </div>
        )}
        <div>
          <dt>Cap</dt>
          <dd>
            <span className="mono">{run.cap}</span>{" "}
            {run.cap === 1 ? "claim" : "claims"}
          </dd>
        </div>
        <div>
          <dt>Model</dt>
          <dd className="mono">{run.model}</dd>
        </div>
      </dl>
      <h3>
        To-do list{" "}
        {run.todos.length > 0 && (
          <span className="muted small">
            {done} of {run.todos.length} done
          </span>
        )}
      </h3>
      {run.todos.length === 0 ? (
        <p className="muted">The agent hasn't written its list yet.</p>
      ) : (
        <ol className="todos" aria-label="To-do list">
          {run.todos.map((todo, position) => (
            // The list is the agent's plan in order, so an item's position is
            // what identifies it.
            <li key={position}>
              <span>{todo.content}</span>
              <TodoChip status={todo.status} />
            </li>
          ))}
        </ol>
      )}
      {run.summary && (
        <>
          <h3>Summary</h3>
          <p className="run-summary">{run.summary}</p>
        </>
      )}
    </>
  );
}
