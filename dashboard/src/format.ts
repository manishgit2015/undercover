import type {
  ClaimSet,
  ConfigurationVersion,
  DecisionKind,
  RunStatus,
  Status,
} from "./api";

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

const day = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
});

const clock = new Intl.DateTimeFormat("en-US", {
  hour: "numeric",
  minute: "2-digit",
  second: "2-digit",
});

export function money(amount: number): string {
  return dollars.format(amount);
}

const smallDollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 4,
});

// What the model cost. A claim costs less than a cent, so this has four decimals.
export function cost(amount: number | null): string {
  return amount === null ? "Not reported" : smallDollars.format(amount);
}

// The judge's grade, from 0.00 to 3.00.
export function grade(score: number | null): string {
  return score === null ? "Not graded" : score.toFixed(2);
}

// A length of time, such as "46 s" or "1 min 35 s".
export function duration(seconds: number | null): string {
  if (seconds === null) return "Not recorded";
  const whole = Math.round(seconds);
  const minutes = Math.floor(whole / 60);
  const rest = `${String(whole % 60)} s`;
  return minutes === 0 ? rest : `${String(minutes)} min ${rest}`;
}

export function date(isoDate: string): string {
  return day.format(new Date(`${isoDate}T00:00:00Z`));
}

export function time(isoTime: string): string {
  return clock.format(new Date(isoTime));
}

const localDay = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});

// A moment in the viewer's time zone, such as "Dec 10, 2026, 2:05:00 PM".
export function dateTime(isoTime: string): string {
  const moment = new Date(isoTime);
  return `${localDay.format(moment)}, ${clock.format(moment)}`;
}

const counts = ["never", "once", "twice"];

// How many times a claim failed, and the last reason.
export function failures(count: number, reason: string | null): string {
  const times = counts[count] ?? `${String(count)} times`;
  const why = reason ? `. Last reason: ${reason}` : "";
  return `Failed ${times}${why}`;
}

export function label(code: string): string {
  const words = code.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export const statusLabels: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
  left_for_handler: "Left for a handler",
};

export const runLabels: Record<RunStatus, string> = {
  running: "Running",
  finished: "Finished",
  stopped: "Stopped",
};

export const claimSetLabels: Record<ClaimSet, string> = {
  evaluation: "Evaluation set",
  held_out: "Held-out set",
};

// Which claims an evaluation works, such as "Held-out set, tiny five".
export function claimsWorked(run: {
  claim_set: ClaimSet;
  tiny: boolean;
}): string {
  return `${claimSetLabels[run.claim_set]}${run.tiny ? ", tiny five" : ""}`;
}

const wholePercent = new Intl.NumberFormat("en-US", { style: "percent" });

export function percent(share: number): string {
  return wholePercent.format(share);
}

export const decisionLabels: Record<DecisionKind, string> = {
  approve: "Approved",
  decline: "Declined",
  refer: "Referred",
};

const addOnNames: Record<string, string> = {
  adventure_sports: "Adventure Sports",
  pre_existing_waiver: "Pre-Existing Condition Waiver",
  electronics_plus: "Electronics Plus",
};

export function addOnName(code: string): string {
  return addOnNames[code] ?? label(code);
}

// What became of a version: a word for its style, and what to show.
export function versionState(version: ConfigurationVersion): [string, string] {
  if (version.current) return ["current", "Current"];
  if (version.kept === null) return ["testing", "Being tested"];
  return version.kept
    ? ["kept", "Kept earlier"]
    : ["rolled-back", "Rolled back"];
}
