import type { Proposal, Round, Stage } from "./api";

export const stageLabels: Record<Stage, string> = {
  first_evaluations: "First evaluations",
  improving: "Improver working",
  change_waiting: "Change waiting for approval",
  evaluating: "Evaluating the new version",
  recipe_waiting: "Recipe waiting for approval",
  finished: "Finished",
  stopped: "Stopped",
};

type StageKind = "working" | "waiting" | "finished" | "stopped";

const stageKinds: Record<Stage, StageKind> = {
  first_evaluations: "working",
  improving: "working",
  change_waiting: "waiting",
  evaluating: "working",
  recipe_waiting: "waiting",
  finished: "finished",
  stopped: "stopped",
};

export const stageKind = (stage: Stage) => stageKinds[stage];

export const isOpen = (round: Round) =>
  ["working", "waiting"].includes(stageKind(round.stage));

// The proposal that a round waits on, if it does.
export const waitingProposal = (round: Round) =>
  stageKind(round.stage) === "waiting"
    ? round.proposals.find((proposal) => proposal.approved === null)
    : undefined;

// What's happening in a round, in a sentence or two.
export function whatsHappening(round: Round): string {
  switch (round.stage) {
    case "first_evaluations":
      return round.evaluations.length === 0
        ? `The round is checking which scores version ${String(round.started_from)}, the current one, still needs.`
        : `Version ${String(round.started_from)}, the current one, needs scores to compare a change with. ${progress(round, round.started_from)}`;
    case "improving":
      if (round.version === null)
        return "The improver is reading the results and working on a change.";
      return round.kept === null
        ? `Version ${String(round.version)} is approved, and the improver is about to have it evaluated.`
        : "Our rule has decided. The improver may propose a better recipe for later rounds.";
    case "change_waiting":
      return "The improver proposes a change to the claim agent. Nothing changes until it's approved.";
    case "evaluating":
      return `Version ${String(round.version)} is working copies of our labelled claims. ${progress(round, round.version)}`;
    case "recipe_waiting":
      return "The improver proposes a new recipe for itself, for later rounds. Nothing changes until it's approved.";
    case "finished":
    case "stopped":
      return outcome(round);
  }
}

// How a round ended, in a sentence or two.
export function outcome(round: Round): string {
  const end =
    round.stage === "stopped"
      ? `Stopped. ${round.ended_why ?? ""}`.trim()
      : "Finished.";
  if (round.version === null) return `${end} ${verdict(round)}.`;
  const version = `Version ${String(round.version)}`;
  return `${end} ${version}: ${verdict(round).toLowerCase()}. ${round.why ?? ""}`.trim();
}

// Which of a stage's evaluations is running, such as "Evaluation 2 of 3 is running."
function progress(round: Round, version: number | null): string {
  const total = String(round.planned);
  const runs = round.evaluations.filter((run) => run.version === version);
  const last = runs.at(-1);
  if (!last || round.planned === 0) return "The evaluations are starting.";
  const position = `Evaluation ${String(runs.length)} of ${total}`;
  return last.status === "running"
    ? `${position} is running.`
    : `${position} has ended.`;
}

// What became of the version that a round tried.
export function verdict(round: Round): string {
  if (round.kept !== null) return round.kept ? "Kept" : "Rolled back";
  if (isOpen(round)) return "No verdict yet";
  return round.version === null
    ? "No change tried"
    : "Rolled back without a verdict";
}

export const proposalNames: Record<Proposal["kind"], string> = {
  change: "Change to the claim agent",
  recipe: "New recipe",
};
