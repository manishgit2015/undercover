import { vi } from "vitest";
import { signIn } from "./auth";
import type {
  Claim,
  ClaimSummary,
  ConfigurationVersion,
  Dispatch,
  Evaluation,
  EvaluationClaim,
  Handler,
  PlatformSettings,
  Policy,
  PreviousClaim,
  Proposal,
  Recipe,
  Round,
  RunClaim,
  Settings,
} from "./api";

// Stands in for the backend: answers "METHOD /path" with the JSON given, or
// with the status and detail given as an error, and a 404 for anything else.
export type Routes = Record<string, unknown>;

export class Refusal {
  constructor(
    readonly status: number,
    readonly detail: unknown,
  ) {}
}

export const dana: Handler = {
  handler_id: "HND-01",
  name: "Dana Whitfield",
  role: "Senior Claims Handler",
  can_approve_over_limit: true,
};

export const marcus: Handler = {
  handler_id: "HND-02",
  name: "Marcus Oyelaran",
  role: "Claims Handler",
  can_approve_over_limit: false,
};

const SIGN_IN = "POST http://auth.test/auth/v1/token?grant_type=password";
export const TOKEN = "test-token";

// What Supabase Auth answers to the right password.
function session(email: string) {
  return {
    access_token: TOKEN,
    token_type: "bearer",
    expires_in: 3600,
    refresh_token: "test-refresh",
    user: { id: "user-1", aud: "authenticated", email },
  };
}

export async function signInAs(email: string) {
  stubApi({});
  await signIn(email, "test-password");
}

// Dana is the signed-in handler, and any password is right, unless the routes say
// otherwise.
export function stubApi(given: Routes) {
  const usual: Routes = {
    "GET /api/signed-in-handler": dana,
    [SIGN_IN]: session("dana.whitfield@undercover.example"),
  };
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    const asked = `${init?.method ?? "GET"} ${path}`;
    const answer = given[asked] ?? usual[asked];
    if (answer === undefined)
      return Promise.resolve(
        Response.json({ detail: "Not found" }, { status: 404 }),
      );
    if (answer instanceof Response) return Promise.resolve(answer.clone());
    if (answer instanceof Refusal)
      return Promise.resolve(
        Response.json({ detail: answer.detail }, { status: answer.status }),
      );
    return Promise.resolve(Response.json(answer));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const claim: Claim = {
  claim_id: "CLM-1002",
  run_id: null,
  policy_id: "POL-2002",
  customer_id: "CUS-3002",
  customer_name: "Tom Becker",
  claim_type: "baggage",
  submitted_on: "2026-07-20",
  incident_date: "2026-06-21",
  incident_location: "Frankfurt, Germany",
  summary: "Suitcase lost on a connecting flight",
  story: "My suitcase never arrived in Prague.",
  items: [
    { description: "Hard-shell suitcase", category: "luggage", amount: 280 },
    { description: "Wool suit", category: "clothing", amount: 870 },
  ],
  amount_claimed: 1150,
  documents: [
    {
      name: "Lost baggage report",
      type: "carrier_report",
      content: "One checked bag not delivered.",
    },
  ],
  status: "waiting",
  thread_id: null,
  failures: 0,
  failure: null,
  decision: null,
  sign_off: null,
  payment: null,
};

export const summary: ClaimSummary = {
  claim_id: "CLM-1002",
  customer_name: "Tom Becker",
  claim_type: "baggage",
  summary: "Suitcase lost on a connecting flight",
  amount_claimed: 1150,
  submitted_on: "2026-07-20",
  status: "waiting",
  decision: null,
  payout: null,
};

export const policy: Policy = {
  policy_id: "POL-2002",
  customer_id: "CUS-3002",
  plan: "premium",
  add_ons: ["electronics_plus"],
  purchased_on: "2026-05-02",
  sold_through: "UnderCover website",
  trip: {
    destination: "Prague, Czech Republic",
    departs_on: "2026-06-20",
    returns_on: "2026-06-30",
    trip_cost: 2400,
  },
  travelers: ["Tom Becker"],
  status: "active",
};

export const history: PreviousClaim[] = [
  {
    claim_id: "CLM-0412",
    filed_on: "2024-08-19",
    incident_date: "2024-08-09",
    claim_type: "baggage_delay",
    summary: "Checked bag arrived 30 hours late in Lisbon",
    outcome: "approved",
    amount_paid: 140,
  },
];

export const runClaim: RunClaim = {
  claim_id: "CLM-1002",
  customer_name: "Tom Becker",
  status: "in_progress",
  decision: null,
  payout: null,
  failures: 0,
  cost: 0.00213,
  tokens: 14000,
  seconds: 21.4,
};

export const dispatch: Dispatch = {
  run_id: 3,
  agents: 3,
  version: 1,
  model: "openai/gpt-6-luna",
  reasoning_effort: "low",
  status: "running",
  started_at: "2026-12-27T14:05:00+00:00",
  finished_at: null,
  seconds: null,
  claims: [
    {
      ...runClaim,
      claim_id: "CLM-1001",
      status: "decided",
      decision: "approve",
      payout: 420,
      cost: 0.0041,
      seconds: 95,
    },
    runClaim,
    { ...runClaim, claim_id: "CLM-1009", cost: null, seconds: 3 },
    {
      ...runClaim,
      claim_id: "CLM-1010",
      status: "waiting",
      cost: null,
      seconds: null,
    },
  ],
  cost: 0.00623,
  summary: {
    approved: 1,
    declined: 0,
    referred: 0,
    waiting_for_sign_off: [],
    left_for_handler: [],
    in_progress: ["CLM-1002", "CLM-1009"],
    waiting: ["CLM-1010"],
  },
};

export const firstVersion: ConfigurationVersion = {
  version: 1,
  instructions: "# Working a claim",
  model: "openai/gpt-6-luna",
  reasoning_effort: "low",
  reason: "The claim agent as our team wrote it",
  based_on: null,
  round_id: null,
  approved_by: null,
  approved_at: null,
  kept: true,
  current: true,
};

export const settings: Settings = {
  payout_approval_limit: 1000,
  objectives: { accuracy: 0.6, grade: 1 },
  noise: {
    accuracy: 0.07,
    grade: 0.15,
    cost_per_claim: 0.15,
    seconds_per_claim: 0.15,
  },
  tolerance: {
    accuracy: 0.1,
    grade: 0.15,
    cost_per_claim: 1,
    seconds_per_claim: 0.25,
  },
  spending_limit: 0.5,
  agents: 25,
};

export const platformSettings: PlatformSettings = {
  current: {
    ...settings,
    settings_id: 1,
    changed_by: null,
    changed_at: null,
  },
  earlier: [],
  models: [
    {
      model: "openai/gpt-6-luna",
      reasoning_efforts: ["none", "low", "medium"],
      input_price: 0.1,
      output_price: 0.5,
    },
  ],
};

export const evaluationClaim: EvaluationClaim = {
  ...runClaim,
  claim_id: "CLM-1002-8",
  source_id: "CLM-1002",
  status: "decided",
  decision: "approve",
  payout: 420,
  reason: "The delay was covered.",
  handler_decision: "approve",
  handler_payout: 420,
  decision_right: true,
  right: true,
  mistake_cost: 0,
  grade: { score: 1.9, letter: "A", same_grounds: 0.9, same_section: 0.2 },
};

export const evaluation: Evaluation = {
  run_id: 8,
  agents: 25,
  version: 1,
  model: "openai/gpt-6-luna",
  reasoning_effort: "low",
  claim_set: "held_out",
  tiny: true,
  status: "finished",
  started_at: "2026-12-27T14:05:00+00:00",
  finished_at: "2026-12-27T14:06:10+00:00",
  seconds: 70,
  cost: 0.0205,
  judge_cost: 0.0012,
  round_id: null,
  measures: {
    decision_accuracy: 0.8,
    accuracy: 0.6,
    mistake_cost: 1530.5,
    straight_through: 0.92,
    grade: 1.854,
    cost_per_claim: 0.0041,
    seconds_per_claim: 34,
  },
  claims: [evaluationClaim],
};

export const recipe: Recipe = {
  version: 1,
  recipe: "1. Read the results.",
  reason: "The first recipe",
  round_id: null,
  approved_by: null,
  approved_at: null,
};

export const heldOut = {
  accuracy: 0.88,
  grade: 1.62,
  cost_per_claim: 0.0021,
  seconds_per_claim: 24,
};

export const round: Round = {
  round_id: 2,
  thread_id: "round-thread",
  stage: "improving",
  settings: platformSettings.current,
  recipe_version: 1,
  started_from: 1,
  planned: 0,
  evaluations: [],
  proposals: [],
  version: null,
  new_recipe: null,
  before: heldOut,
  after: null,
  kept: null,
  why: null,
  cost: { improver: 0.0123, evaluations: 0.1, judge: 0.002, total: 0.1143 },
  started_by: "Dana Whitfield",
  started_at: "2026-12-28T10:00:00+00:00",
  stopped_by: null,
  ended_at: null,
  ended_why: null,
};

export const proposal: Proposal = {
  proposal_id: 5,
  round_id: 2,
  kind: "change",
  reason: "Receipts were missed",
  proposed_at: "2026-12-28T10:05:00+00:00",
  approved: null,
  decided_by: null,
  decided_at: null,
  rejection: null,
  change: {
    based_on: 1,
    lines: [
      {
        kind: "removed",
        text: "Be quick.",
        old_line: 9,
        new_line: null,
      },
      {
        kind: "added",
        text: "Check the receipts.",
        old_line: null,
        new_line: 9,
      },
    ],
    model_before: "openai/gpt-6-luna",
    model_after: "openai/gpt-6-luna",
    reasoning_effort_before: "low",
    reasoning_effort_after: "medium",
  },
  recipe: null,
};
