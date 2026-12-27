import { Fragment } from "react";
import { Link } from "react-router";
import type { RunSummary } from "../api";
import { money } from "../format";

// What became of a dispatch's claims, from the backend's records.
export function SummaryView({ summary }: Readonly<{ summary: RunSummary }>) {
  const lists = [
    ["Waiting for a sign-off", summary.waiting_for_sign_off],
    ["Left for a handler", summary.left_for_handler.map(named)],
    ["Still in progress", summary.in_progress.map(named)],
    ["Still waiting", summary.waiting.map(named)],
  ] as const;
  return (
    <>
      <h3>Summary</h3>
      <p className="run-summary">
        {summary.approved} approved, {summary.declined} declined and{" "}
        {summary.referred} referred.
      </p>
      <dl className="facts">
        {lists.map(
          ([title, claims]) =>
            claims.length > 0 && (
              <ClaimList key={title} title={title} claims={claims} />
            ),
        )}
      </dl>
    </>
  );
}

interface Named {
  claim_id: string;
  payout?: number;
}

function named(claimId: string): Named {
  return { claim_id: claimId };
}

function ClaimList({
  title,
  claims,
}: Readonly<{ title: string; claims: readonly Named[] }>) {
  return (
    <div className="wide">
      <dt>{title}</dt>
      <dd>
        {claims.map(({ claim_id: claimId, payout }, position) => (
          <Fragment key={claimId}>
            {position > 0 && ", "}
            <Link className="mono" to={`/claims/${claimId}`}>
              {claimId}
            </Link>
            {payout !== undefined && ` (${money(payout)})`}
          </Fragment>
        ))}
      </dd>
    </div>
  );
}
