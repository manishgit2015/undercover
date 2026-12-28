import type { Margins, Settings } from "./api";
import { money } from "./format";

type Unit = "dollars" | "percent" | "points" | "grade" | "agents";

interface Field {
  label: string;
  unit: Unit;
  // The least and the most a handler may type.
  min: number;
  max: number;
  read: (settings: Settings) => number;
}

const MOST_DOLLARS = 10_000_000;
const MOST_GRADE = 3;
const MOST_PERCENT_OF_BEFORE = 1000;

export const measures = {
  accuracy: { name: "Accuracy", unit: "points", max: 100 },
  grade: { name: "Grade", unit: "grade", max: MOST_GRADE },
  cost_per_claim: {
    name: "Cost per claim",
    unit: "percent",
    max: MOST_PERCENT_OF_BEFORE,
  },
  seconds_per_claim: {
    name: "Time per claim",
    unit: "percent",
    max: MOST_PERCENT_OF_BEFORE,
  },
} as const;
export type Measure = keyof typeof measures;
export const measureNames = Object.keys(measures) as Measure[];

export type FieldName =
  | "payout_approval_limit"
  | "spending_limit"
  | "agents"
  | `objectives.${"accuracy" | "grade"}`
  | `noise.${Measure}`
  | `tolerance.${Measure}`;

const marginFields = Object.fromEntries(
  measureNames.flatMap((measure) => {
    const { name, unit, max } = measures[measure];
    return (["noise", "tolerance"] as const).map((margin) => [
      `${margin}.${measure}`,
      {
        label: `${name}, ${margin}`,
        unit,
        min: 0,
        max,
        read: (settings: Settings) => settings[margin][measure],
      },
    ]);
  }),
) as Record<`${"noise" | "tolerance"}.${Measure}`, Field>;

export const fields: Record<FieldName, Field> = {
  payout_approval_limit: {
    label: "Approval limit",
    unit: "dollars",
    min: 0,
    max: MOST_DOLLARS,
    read: (settings) => settings.payout_approval_limit,
  },
  spending_limit: {
    label: "Spending limit for each round",
    unit: "dollars",
    min: 0,
    max: MOST_DOLLARS,
    read: (settings) => settings.spending_limit,
  },
  agents: {
    label: "Claim agents at once",
    unit: "agents",
    min: 1,
    max: 25,
    read: (settings) => settings.agents,
  },
  "objectives.accuracy": {
    label: "Accuracy, objective",
    unit: "percent",
    min: 0,
    max: 100,
    read: (settings) => settings.objectives.accuracy,
  },
  "objectives.grade": {
    label: "Grade, objective",
    unit: "grade",
    min: 0,
    max: MOST_GRADE,
    read: (settings) => settings.objectives.grade,
  },
  ...marginFields,
};
const fieldNames = Object.keys(fields) as FieldName[];

// What a handler types: a share of 0.15 is 15.
export type Form = Record<FieldName, string>;

const asHundredths = (unit: Unit) => unit === "percent" || unit === "points";

export function toForm(settings: Settings): Form {
  const typed = fieldNames.map((name) => {
    const { read, unit } = fields[name];
    const value = read(settings);
    return [name, String(asHundredths(unit) ? inHundredths(value) : value)];
  });
  return Object.fromEntries(typed) as Form;
}

// 0.07 is 7, and not the 7.000000000000001 that multiplying gives.
function inHundredths(share: number): number {
  return Number((share * 100).toFixed(6));
}

export function fromForm(form: Form): Settings {
  const value = (name: FieldName) => {
    const typed = Number(form[name]);
    return asHundredths(fields[name].unit) ? typed / 100 : typed;
  };
  const margins = (margin: "noise" | "tolerance") => ({
    accuracy: value(`${margin}.accuracy`),
    grade: value(`${margin}.grade`),
    cost_per_claim: value(`${margin}.cost_per_claim`),
    seconds_per_claim: value(`${margin}.seconds_per_claim`),
  });
  return {
    payout_approval_limit: value("payout_approval_limit"),
    objectives: {
      accuracy: value("objectives.accuracy"),
      grade: value("objectives.grade"),
    },
    noise: margins("noise"),
    tolerance: margins("tolerance"),
    spending_limit: value("spending_limit"),
    agents: value("agents"),
  };
}

export const unitLabels: Record<Unit, string> = {
  dollars: "USD",
  percent: "%",
  points: "points",
  grade: "of 3",
  agents: "agents",
};

function show(value: number, unit: Unit): string {
  if (unit === "dollars") return money(value);
  if (unit === "percent") return `${String(inHundredths(value))}%`;
  if (unit === "points") return `${String(inHundredths(value))} points`;
  return String(value);
}

// How far a measure may move, such as "7 points" or "15%".
export function showMargin(margins: Margins, measure: Measure): string {
  return show(margins[measure], measures[measure].unit);
}

// Each value that differs, such as "Approval limit: $1,000.00 to $200.00".
export function changes(before: Settings, after: Settings): string[] {
  return fieldNames
    .filter((name) => fields[name].read(before) !== fields[name].read(after))
    .map((name) => {
      const { label, read, unit } = fields[name];
      return `${label}: ${show(read(before), unit)} to ${show(read(after), unit)}`;
    });
}
