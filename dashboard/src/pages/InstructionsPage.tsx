import { api } from "../api";
import { Message } from "../components/Message";
import { useLoad } from "../useLoad";

export function InstructionsPage() {
  const { data, error } = useLoad(api.getInstructions);

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="lead">
        What the agent is told: how to run the queue, and how to work each
        claim. It looks up the policy wording and the claims manual a section at
        a time. This page is read only.
      </p>
      {data ? (
        <>
          <section className="panel" aria-labelledby="queue-instructions">
            <h2 id="queue-instructions">Running the queue</h2>
            <pre className="instructions">{data.queue}</pre>
          </section>
          <section className="panel" aria-labelledby="claim-instructions">
            <h2 id="claim-instructions">Working a claim</h2>
            <pre className="instructions">{data.claim}</pre>
          </section>
        </>
      ) : (
        <Message error={error} />
      )}
    </>
  );
}
