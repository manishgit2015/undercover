import { useState } from "react";
import { api, type Round } from "../api";
import { StageChip } from "../components/Chips";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { HeldOutChart } from "../components/HeldOutChart";
import { Message } from "../components/Message";
import { NotAllowed } from "../components/NotAllowed";
import { PageHeader } from "../components/PageHeader";
import { ProposalPanel } from "../components/ProposalPanel";
import { Recipes } from "../components/Recipes";
import { RoundDetails } from "../components/RoundDetails";
import { cost, dateTime, money, time } from "../format";
import { useHandler } from "../handler";
import {
  isOpen,
  outcome,
  verdict,
  waitingProposal,
  whatsHappening,
} from "../rounds";
import { REFRESH_MS, useLoad } from "../useLoad";
import { useSend } from "../useSend";

async function loadPage() {
  const [rounds, scores, versions, recipes, settings] = await Promise.all([
    api.listRounds(),
    api.listVersionScores(),
    api.listConfigurations(),
    api.listRecipes(),
    api.getSettings(),
  ]);
  return { rounds, scores, versions, recipes, settings: settings.current };
}

export function ImprovementPage() {
  const handler = useHandler();
  const { data, error, reload } = useLoad(loadPage, REFRESH_MS);
  const round = data?.rounds.find(isOpen);
  const proposal = round && waitingProposal(round);
  return (
    <>
      <PageHeader title="Improvement">
        In a round, the improver proposes one change to the claim agent. A
        handler approves or rejects it, and our rule keeps it only if it does
        better on claims whose answers the improver never sees.
      </PageHeader>
      <div className="stack">
        {!handler.can_approve_over_limit && !proposal && (
          <NotAllowed action="start or stop a round, or decide on a proposal" />
        )}
        {data ? (
          <>
            {round ? (
              <OpenRound round={round} onStopped={reload} />
            ) : (
              <NoRound
                last={data.rounds[0]}
                spendingLimit={data.settings.spending_limit}
                onStarted={reload}
              />
            )}
            {proposal && (
              <ProposalPanel
                key={proposal.proposal_id}
                proposalId={proposal.proposal_id}
                onDecided={reload}
              />
            )}
            <section className="panel" aria-labelledby="chart-title">
              <h2 id="chart-title">Each version on the held-out claims</h2>
              <p className="panel-lead">
                The average of a version's evaluations in rounds. The objective
                is the least a version may score to be kept. The held-out claims
                are 25 whose answers the improver never sees.
              </p>
              <HeldOutChart
                scores={data.scores}
                versions={data.versions}
                objectives={data.settings.objectives}
              />
            </section>
            <Rounds rounds={data.rounds} />
            <Recipes recipes={data.recipes} />
          </>
        ) : (
          <Message error={error} />
        )}
      </div>
    </>
  );
}

function NoRound({
  last,
  spendingLimit,
  onStarted,
}: Readonly<{
  last?: Round;
  spendingLimit: number;
  onStarted: () => void;
}>) {
  const handler = useHandler();
  const { error, sending, send } = useSend();
  const [startedAt, setStartedAt] = useState<string>();
  return (
    <section className="panel" aria-labelledby="start-title">
      <h2 id="start-title">No round is open</h2>
      <p className="panel-lead">
        A round may spend up to {money(spendingLimit)}, set on the Settings
        page. It waits for a handler before anything changes.
      </p>
      {last && (
        <p className="prose last-round">
          <strong>Round {last.round_id}:</strong> {outcome(last)}
        </p>
      )}
      {handler.can_approve_over_limit && (
        <button
          type="button"
          className="button"
          disabled={sending}
          onClick={() => {
            setStartedAt(undefined);
            send(api.startRound(), () => {
              setStartedAt(new Date().toISOString());
              onStarted();
            });
          }}
        >
          Start a round
        </button>
      )}
      {startedAt && (
        <p className="form-note spaced" role="status">
          Started at {time(startedAt)}. It appears here in a few seconds.
        </p>
      )}
      {error && (
        <p className="form-error spaced" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

function OpenRound({
  round,
  onStopped,
}: Readonly<{ round: Round; onStopped: () => void }>) {
  const handler = useHandler();
  const [stopping, setStopping] = useState(false);
  return (
    <section className="panel" aria-labelledby="open-title">
      <div className="run-heading">
        <div className="page-title">
          <h2 id="open-title">Round {round.round_id}</h2>
          <StageChip stage={round.stage} />
        </div>
        {handler.can_approve_over_limit && (
          <button
            type="button"
            className="button secondary"
            onClick={() => {
              setStopping(true);
            }}
          >
            Stop the round
          </button>
        )}
      </div>
      <p className="prose round-now" role="status">
        {whatsHappening(round)}
      </p>
      {round.version !== null && round.kept !== null && (
        <p className="prose round-now">
          <strong>
            Version {round.version}: {verdict(round).toLowerCase()}.
          </strong>{" "}
          {round.why}
        </p>
      )}
      <p className="muted small">
        Started by {round.started_by}, {dateTime(round.started_at)}. It has
        spent <span className="mono">{cost(round.cost.total)}</span> of{" "}
        <span className="mono">{money(round.settings.spending_limit)}</span>.
      </p>
      {stopping && (
        <ConfirmDialog
          title={`Stop round ${String(round.round_id)}?`}
          action="Stop the round"
          danger
          onConfirm={() => api.stopRound(round.round_id)}
          onDone={onStopped}
          onClose={() => {
            setStopping(false);
          }}
        >
          <p>
            It can't be carried on with afterwards. A version that hasn't been
            kept is rolled back, and what the round has spent stays spent.
          </p>
        </ConfirmDialog>
      )}
    </section>
  );
}

function Rounds({ rounds }: Readonly<{ rounds: Round[] }>) {
  return (
    <section className="panel" aria-labelledby="rounds-title">
      <h2 id="rounds-title">Rounds so far</h2>
      {rounds.length === 0 ? (
        <>
          <p className="muted">No round yet.</p>
          <p className="muted">
            Each round is kept here, with what it tried and what it cost.
          </p>
        </>
      ) : (
        <ul className="reads" aria-label="Rounds">
          {rounds.map((round) => (
            <li key={round.round_id}>
              <details>
                <summary>
                  <span className="round-summary">
                    <strong>Round {round.round_id}</strong>
                    <StageChip stage={round.stage} />
                    <span>{verdict(round)}</span>
                    <span className="muted small">
                      {round.started_by}, {dateTime(round.started_at)}
                    </span>
                    <span className="mono">{cost(round.cost.total)}</span>
                  </span>
                </summary>
                <div className="round-details">
                  <RoundDetails round={round} />
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
