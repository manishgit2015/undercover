import { type ReactNode, type SyntheticEvent, useState } from "react";
import { time } from "../format";

const MOST_AGENTS = 25;

// Starts a run with up to N claim agents at once, and any other choices in its
// children. The agent's service does the
// work, so a start is refused when it's busy or isn't running.
export function StartForm({
  action,
  start,
  onStarted,
  children,
}: Readonly<{
  action: string;
  start: (agents: number) => Promise<unknown>;
  onStarted: () => void;
  children?: ReactNode;
}>) {
  const [agents, setAgents] = useState("3");
  const [error, setError] = useState<string>();
  const [startedAt, setStartedAt] = useState<string>();
  const [sending, setSending] = useState(false);

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setSending(true);
    setError(undefined);
    setStartedAt(undefined);
    start(Number(agents))
      .then(
        () => {
          setStartedAt(new Date().toISOString());
          onStarted();
        },
        (reason: unknown) => {
          setError(
            reason instanceof Error ? reason.message : "The start failed",
          );
        },
      )
      .finally(() => {
        setSending(false);
      });
  }

  return (
    <form className="form start" onSubmit={submit}>
      {children}
      <label>
        Claim agents at once
        <input
          type="number"
          min={1}
          max={MOST_AGENTS}
          required
          value={agents}
          onChange={(event) => {
            setAgents(event.target.value);
          }}
        />
      </label>
      <button type="submit" className="button" disabled={sending}>
        {action}
      </button>
      {startedAt && (
        <p className="form-note" role="status">
          Started at {time(startedAt)}. It appears here in a few seconds.
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
