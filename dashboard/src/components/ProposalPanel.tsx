import { useCallback, useState } from "react";
import { api, type Proposal } from "../api";
import { useHandler } from "../handler";
import { useLoad } from "../useLoad";
import { ConfigurationDiffView } from "./ConfigurationDiffView";
import { ConfirmDialog } from "./ConfirmDialog";
import { Diff } from "./Diff";
import { Message } from "./Message";
import { NotAllowed } from "./NotAllowed";

// A proposal that waits for a handler. It's loaded once, so nothing moves while the
// handler reads it or types.
export function ProposalPanel({
  proposalId,
  onDecided,
}: Readonly<{ proposalId: number; onDecided: () => void }>) {
  const load = useCallback(() => api.getProposal(proposalId), [proposalId]);
  const { data: proposal, error } = useLoad(load);
  return (
    <section className="panel" aria-labelledby="proposal-title">
      <h2 id="proposal-title">
        {proposal?.kind === "recipe" ? "Proposed recipe" : "Proposed change"}
      </h2>
      {proposal ? (
        <>
          <h3>The improver's reason</h3>
          <p className="prose proposal-reason">{proposal.reason}</p>
          {proposal.change && <ConfigurationDiffView diff={proposal.change} />}
          {proposal.recipe && (
            <Diff label="Changes to the recipe" lines={proposal.recipe.lines} />
          )}
          <Decide proposal={proposal} onDecided={onDecided} />
        </>
      ) : (
        <Message error={error} />
      )}
    </section>
  );
}

function Decide({
  proposal,
  onDecided,
}: Readonly<{ proposal: Proposal; onDecided: () => void }>) {
  const handler = useHandler();
  const [asking, setAsking] = useState<"approve" | "reject">();
  const [reason, setReason] = useState("");
  const change = proposal.kind === "change";
  const what = change ? "change" : "recipe";
  if (!handler.can_approve_over_limit)
    return (
      <div className="proposal-actions">
        <NotAllowed
          action={`approve or reject this ${what}, or stop the round`}
        />
      </div>
    );

  const approving = asking === "approve";
  return (
    <>
      <div className="actions proposal-actions">
        <button
          type="button"
          className="button"
          onClick={() => {
            setAsking("approve");
          }}
        >
          Approve
        </button>
        <button
          type="button"
          className="button secondary"
          onClick={() => {
            setAsking("reject");
          }}
        >
          Reject
        </button>
      </div>
      {asking && (
        <ConfirmDialog
          title={`${approving ? "Approve" : "Reject"} this ${what}?`}
          action={`${approving ? "Approve" : "Reject"} the ${what}`}
          danger={!approving}
          onConfirm={() =>
            api.decideProposal(
              proposal.proposal_id,
              approving ? null : reason.trim(),
            )
          }
          onDone={onDecided}
          onClose={() => {
            setAsking(undefined);
          }}
        >
          {approving ? (
            <p>
              {change
                ? "The new version is evaluated three times. It replaces the current one only if our rule keeps it."
                : "The improver follows the new recipe from the next round."}
            </p>
          ) : (
            <label className="field">
              Why it's rejected. The improver reads this and may propose again.
              <textarea
                rows={4}
                required
                value={reason}
                onChange={(event) => {
                  const { value } = event.target;
                  setReason(value);
                  event.target.setCustomValidity(
                    value.trim() ? "" : "Say why it's rejected",
                  );
                }}
              />
            </label>
          )}
        </ConfirmDialog>
      )}
    </>
  );
}
