import type { Claim, Status } from "../api";
import { money, time } from "../format";
import { DecisionChip } from "./Chips";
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

export function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const { decision, payment, sign_off: signOff } = claim;

  return (
    <section className="panel" aria-labelledby="decision-title">
      <h2 id="decision-title">Decision</h2>
      {!decision && <p className="muted">{waiting[claim.status]}</p>}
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
          <p className="small muted">Decided at {time(decision.decided_at)}</p>
        </>
      )}
      {payment && (
        <p className="payment">
          Paid <span className="mono">{money(payment.amount)}</span>
          {signOff &&
            `, signed off by ${signOff.signed_off_by} at ${time(signOff.signed_off_at)}`}
        </p>
      )}
      {signOff && !payment && (
        <p className="payment">
          Signed off by {signOff.signed_off_by} at {time(signOff.signed_off_at)}
          . The agent is paying the claim.
        </p>
      )}
      {decision?.decision === "approve" &&
        !payment &&
        claim.status === "decided" && <p className="payment">Not paid yet</p>}
      {decision && claim.status === "waiting_for_sign_off" && (
        <div className="sign-off">
          <p>
            The payment of{" "}
            <span className="mono">{money(decision.payout)}</span> is over the
            approval limit and waits for a handler's sign-off.
          </p>
          <SignOffForm claimId={claim.claim_id} onSignedOff={onSignedOff} />
        </div>
      )}
    </section>
  );
}
