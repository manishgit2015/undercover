import type { Claim, Status } from "../api";
import { dateTime, money } from "../format";
import { useHandler } from "../handler";
import { DecisionChip } from "./Chips";
import { NotAllowed } from "./NotAllowed";
import { SignOffForm } from "./SignOffForm";

// What the panel says while a claim has no decision.
const waiting: Record<Status, string> = {
  waiting: "The agent hasn't started on this claim.",
  in_progress: "The agent is working on this claim.",
  left_for_handler:
    "The agent couldn't decide this claim, so it's left for a handler to decide outside the dashboard.",
  waiting_for_sign_off: "",
  decided: "",
};

function undecided(claim: Claim): string {
  return claim.run_id === null
    ? waiting[claim.status]
    : "The agent hasn't decided this claim.";
}

export function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const { decision, payment, sign_off: signOff } = claim;

  return (
    <section className="panel" aria-labelledby="decision-title">
      <h2 id="decision-title">Decision</h2>
      {!decision && <p className="muted">{undecided(claim)}</p>}
      {decision && (
        <>
          <div className="decision-line">
            <DecisionChip decision={decision.decision} />
            {decision.decision === "approve" && (
              <span className="payout mono">{money(decision.payout)}</span>
            )}
          </div>
          <p className="section-ref">{decision.section}</p>
          <p className="reason">{decision.reason}</p>
          <p className="small muted">Decided {dateTime(decision.decided_at)}</p>
        </>
      )}
      {payment && (
        <p className="payment">
          Paid <span className="mono">{money(payment.amount)}</span>
          {signOff &&
            `, signed off by ${signOff.signed_off_by} at ${dateTime(signOff.signed_off_at)}`}
        </p>
      )}
      {signOff && !payment && (
        <p className="payment">
          Signed off by {signOff.signed_off_by} at{" "}
          {dateTime(signOff.signed_off_at)}. The agent is paying the claim.
        </p>
      )}
      {decision?.decision === "approve" &&
        !payment &&
        claim.status === "decided" && (
          <p className="payment">
            {claim.run_id === null
              ? "Not paid yet"
              : "This is an evaluation's copy of a claim, so it's never paid."}
          </p>
        )}
      {decision && claim.status === "waiting_for_sign_off" && (
        <HeldPayout
          claim={claim}
          payout={decision.payout}
          onSignedOff={onSignedOff}
        />
      )}
    </section>
  );
}

function HeldPayout({
  claim,
  payout,
  onSignedOff,
}: Readonly<{ claim: Claim; payout: number; onSignedOff: () => void }>) {
  const isCopy = claim.run_id !== null;
  const handler = useHandler();
  return (
    <div className="sign-off">
      <p>
        The payment of <span className="mono">{money(payout)}</span> is over the
        approval limit
        {isCopy
          ? ". This is an evaluation's copy of a claim, so nobody signs it off and it's never paid."
          : " and waits for a handler's sign-off."}
      </p>
      {!isCopy && handler.can_approve_over_limit && (
        <SignOffForm claimId={claim.claim_id} onSignedOff={onSignedOff} />
      )}
      {!isCopy && !handler.can_approve_over_limit && (
        <NotAllowed action="sign off this payout" />
      )}
    </div>
  );
}
