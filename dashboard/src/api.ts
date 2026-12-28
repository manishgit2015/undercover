import { accessToken, signOut } from "./auth";

export type Status =
  | "waiting"
  | "in_progress"
  | "waiting_for_sign_off"
  | "decided"
  | "left_for_handler";
export type DecisionKind = "approve" | "decline" | "refer";
export type StepKind = "tool_call" | "tool_result" | "message" | "read";
export type ClaimSet = "evaluation" | "held_out";
export type RunStatus = "running" | "finished" | "stopped";

export interface ClaimSummary {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  amount_claimed: number;
  submitted_on: string;
  status: Status;
  decision: DecisionKind | null;
  payout: number | null;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Decision {
  decision: DecisionKind;
  payout: number;
  section: string;
  reason: string;
  decided_at: string;
}

export interface SignOff {
  signed_off_by: string;
  signed_off_at: string;
}

export interface Payment {
  amount: number;
  paid_at: string;
  signed_off_by: string | null;
  signed_off_at: string | null;
}

export interface Claim {
  claim_id: string;
  // Set on a copy, which belongs to one evaluation.
  run_id: number | null;
  policy_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: ClaimDocument[];
  status: Status;
  thread_id: string | null;
  failures: number;
  failure: string | null;
  decision: Decision | null;
  sign_off: SignOff | null;
  payment: Payment | null;
}

export interface Policy {
  policy_id: string;
  customer_id: string;
  plan: string;
  add_ons: string[];
  purchased_on: string;
  sold_through: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
  status: string;
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  incident_date: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  can_approve_over_limit: boolean;
}

export interface Step {
  step_id: number;
  thread_id: string;
  kind: StepKind;
  content: string;
  created_at: string;
}

export interface Instructions {
  claim: string;
}

export interface Run {
  run_id: number;
  agents: number;
  model: string;
  reasoning_effort: string;
  status: RunStatus;
  started_at: string;
  finished_at: string | null;
  seconds: number | null;
}

export interface RunClaim {
  claim_id: string;
  customer_name: string;
  status: Status;
  decision: DecisionKind | null;
  payout: number | null;
  failures: number;
  cost: number | null;
  tokens: number | null;
  seconds: number | null;
}

export interface HeldPayout {
  claim_id: string;
  payout: number;
}

export interface RunSummary {
  approved: number;
  declined: number;
  referred: number;
  waiting_for_sign_off: HeldPayout[];
  left_for_handler: string[];
  in_progress: string[];
  waiting: string[];
}

export interface Dispatch extends Run {
  claims: RunClaim[];
  cost: number | null;
  summary: RunSummary;
}

export interface Measures {
  decision_accuracy: number;
  accuracy: number;
  mistake_cost: number;
  straight_through: number;
  cost_per_claim: number | null;
  seconds_per_claim: number | null;
}

export interface EvaluationSummary extends Run {
  claim_set: ClaimSet;
  tiny: boolean;
  cost: number | null;
  measures: Measures | null;
}

export interface EvaluationClaim extends RunClaim {
  source_id: string;
  reason: string | null;
  handler_decision: DecisionKind;
  handler_payout: number;
  decision_right: boolean;
  right: boolean;
  mistake_cost: number;
}

export interface Evaluation extends EvaluationSummary {
  claims: EvaluationClaim[];
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const body = (await response.json()) as { detail?: unknown };
    const detail =
      typeof body.detail === "string" ? body.detail : "The request failed";
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

// A request that the backend answers only for a signed-in handler. When the sign-in
// is no longer valid, the dashboard goes back to its sign-in page.
async function signed<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${await accessToken()}`);
  try {
    return await request<T>(path, { ...init, headers });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) await signOut();
    throw error;
  }
}

function post<T>(path: string, body?: object): Promise<T> {
  return signed<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

const claimPath = (claimId: string) =>
  `/api/claims/${encodeURIComponent(claimId)}`;

export const api = {
  listClaims: () => request<ClaimSummary[]>("/api/claims"),
  getClaim: (claimId: string) => request<Claim>(claimPath(claimId)),
  listSteps: (claimId: string) =>
    request<Step[]>(`${claimPath(claimId)}/steps`),
  getPolicy: (policyId: string) =>
    request<Policy>(`/api/policies/${encodeURIComponent(policyId)}`),
  getClaimHistory: (customerId: string) =>
    request<PreviousClaim[]>(
      `/api/customers/${encodeURIComponent(customerId)}/claims`,
    ),
  getInstructions: () => request<Instructions>("/api/instructions"),
  // The latest dispatch, or null before the first one.
  getLatestDispatch: () =>
    request<Dispatch>("/api/dispatches/latest").catch((error: unknown) => {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }),
  startDispatch: (agents: number) =>
    post<{ agents: number }>("/api/dispatches/start", { agents }),
  listEvaluations: () => request<EvaluationSummary[]>("/api/evaluations"),
  getEvaluation: (runId: string) =>
    request<Evaluation>(`/api/evaluations/${encodeURIComponent(runId)}`),
  startEvaluation: (agents: number, claimSet: ClaimSet, tiny: boolean) =>
    post<{ agents: number }>("/api/evaluations/start", {
      agents,
      claim_set: claimSet,
      tiny,
    }),
  getSignedInHandler: () => signed<Handler>("/api/signed-in-handler"),
  signOff: (claimId: string) => post<Claim>(`${claimPath(claimId)}/sign-off`),
};
