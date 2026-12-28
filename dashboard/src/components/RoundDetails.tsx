import type { ProposalSummary, Round, Scores } from "../api";
import { cost, dateTime, duration, grade, money, percent } from "../format";
import { proposalNames, stageKind, verdict } from "../rounds";
import { type Measure, measureNames, measures, showMargin } from "../settings";
import { VersionLink } from "./VersionLink";

// Everything a round keeps: what it tried, how it did, who decided what, and its cost.
export function RoundDetails({ round }: Readonly<{ round: Round }>) {
  return (
    <>
      <dl className="facts">
        <Fact title="Started">
          {round.started_by}, {dateTime(round.started_at)}
        </Fact>
        {round.ended_at && (
          <Fact title={round.stage === "stopped" ? "Stopped" : "Finished"}>
            {round.stopped_by && `${round.stopped_by}, `}
            {dateTime(round.ended_at)}
          </Fact>
        )}
        <Fact title="Recipe followed">Version {round.recipe_version}</Fact>
        <Fact title="Started from">
          <VersionLink version={round.started_from} />
        </Fact>
        <Fact title="Version tried">
          {round.version === null ? (
            "None"
          ) : (
            <VersionLink version={round.version} />
          )}
        </Fact>
        {round.new_recipe !== null && (
          <Fact title="New recipe">Version {round.new_recipe}</Fact>
        )}
        <Fact title="Cost, of the limit">
          <span className="mono">{cost(round.cost.total)}</span> of{" "}
          <span className="mono">{money(round.settings.spending_limit)}</span>
        </Fact>
        <Fact title="Improver, evaluations, judge">
          <span className="mono">
            {cost(round.cost.improver)}, {cost(round.cost.evaluations)},{" "}
            {cost(round.cost.judge)}
          </span>
        </Fact>
        <Fact title="Claim agents at once">{round.settings.agents}</Fact>
        {round.ended_why && (
          <div className="wide">
            <dt>Why it stopped</dt>
            <dd className="prose">{round.ended_why}</dd>
          </div>
        )}
        {round.version !== null && (
          <div className="wide">
            <dt>Verdict</dt>
            <dd className="prose">
              {verdict(round)}
              {round.why && `. ${round.why}`}
            </dd>
          </div>
        )}
      </dl>
      <ScoresTable round={round} />
      <Proposals round={round} />
    </>
  );
}

function Fact({
  title,
  children,
}: Readonly<{ title: string; children: React.ReactNode }>) {
  return (
    <div>
      <dt>{title}</dt>
      <dd>{children}</dd>
    </div>
  );
}

const shown: Record<Measure, (value: number | null) => string> = {
  accuracy: (value) => (value === null ? "Not scored" : percent(value)),
  grade,
  cost_per_claim: cost,
  seconds_per_claim: duration,
};

function ScoresTable({ round }: Readonly<{ round: Round }>) {
  const { settings, before, after } = round;
  const objective = (measure: Measure) =>
    measure === "accuracy" || measure === "grade"
      ? shown[measure](settings.objectives[measure])
      : "None";
  const score = (scores: Scores | null, measure: Measure) =>
    scores ? shown[measure](scores[measure]) : "None yet";
  return (
    <>
      <h3>Held-out scores, and the settings it worked to</h3>
      <div className="table-scroll">
        <table
          className="table"
          aria-label={`Held-out scores of round ${String(round.round_id)}`}
        >
          <thead>
            <tr>
              <th>Measure</th>
              <th className="num">Before</th>
              <th className="num">After</th>
              <th className="num">Objective</th>
              <th className="num">Noise</th>
              <th className="num">Tolerance</th>
            </tr>
          </thead>
          <tbody>
            {measureNames.map((measure) => (
              <tr key={measure}>
                <td>{measures[measure].name}</td>
                <td className="num mono">{score(before, measure)}</td>
                <td className="num mono">{score(after, measure)}</td>
                <td className="num mono">{objective(measure)}</td>
                <td className="num mono">
                  {showMargin(settings.noise, measure)}
                </td>
                <td className="num mono">
                  {showMargin(settings.tolerance, measure)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Proposals({ round }: Readonly<{ round: Round }>) {
  if (round.proposals.length === 0) return null;
  const waiting = stageKind(round.stage) === "waiting";
  return (
    <>
      <h3 className="spaced">What the improver proposed</h3>
      <ol
        className="history"
        aria-label={`Proposals of round ${String(round.round_id)}`}
      >
        {round.proposals.map((proposal) => (
          <li key={proposal.proposal_id}>
            <p>
              <strong>{proposalNames[proposal.kind]}</strong>{" "}
              <span className="muted small">
                {dateTime(proposal.proposed_at)}
              </span>
            </p>
            <p className="prose">{proposal.reason}</p>
            <p className="prose">{outcome(proposal, waiting)}</p>
          </li>
        ))}
      </ol>
    </>
  );
}

function outcome(proposal: ProposalSummary, waiting: boolean): string {
  const { approved, decided_by: by, decided_at: at, rejection } = proposal;
  if (approved === null || !by || !at)
    return waiting ? "Waiting for approval" : "Never decided";
  const who = `by ${by}, ${dateTime(at)}`;
  return approved ? `Approved ${who}` : `Rejected ${who}: ${rejection ?? ""}`;
}
