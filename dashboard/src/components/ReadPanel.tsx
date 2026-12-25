import type { Step } from "../api";
import { sectionsRead } from "../sections";
import { Message } from "./Message";

export function ReadPanel({
  steps,
  error,
}: Readonly<{ steps?: Step[]; error?: Error }>) {
  const sections = steps && sectionsRead(steps);
  return (
    <section className="panel" aria-labelledby="read-title">
      <h2 id="read-title">What the agent read</h2>
      {!sections && <Message error={error} />}
      {sections?.length === 0 && (
        <p className="muted">
          No sections yet. The sections of the policy wording and the claims
          manual the agent reads appear here.
        </p>
      )}
      {sections && sections.length > 0 && (
        <ul className="reads">
          {sections.map((section) => (
            <li key={section.heading}>
              <details>
                <summary>{section.heading}</summary>
                <p className="section-text">{section.text}</p>
              </details>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
