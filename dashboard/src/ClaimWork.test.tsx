import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";
import { App } from "./App";
import type { Claim, Decision, Step } from "./api";
import { dateTime } from "./format";
import {
  Refusal,
  TOKEN,
  claim,
  history,
  marcus,
  policy,
  stubApi,
} from "./testing";

const decidedAt = "2026-09-27T17:06:16+00:00";

const steps: Step[] = [
  {
    step_id: 1,
    thread_id: "t-1",
    kind: "tool_call",
    content: 'get_claim(claim_id="CLM-1002")',
    created_at: decidedAt,
  },
  {
    step_id: 2,
    thread_id: "t-1",
    kind: "tool_result",
    content: `get_claim: {"claim_id":"CLM-1002","story":"${"A long story. ".repeat(10)}"}`,
    created_at: decidedAt,
  },
  {
    step_id: 3,
    thread_id: "t-1",
    kind: "message",
    content: "Approved and paid.",
    created_at: decidedAt,
  },
];

function showClaim(shown: Claim, stepsShown: Step[] = []) {
  const routes: Record<string, unknown> = {
    "GET /api/claims/CLM-1002": shown,
    "GET /api/claims/CLM-1002/steps": stepsShown,
    "GET /api/policies/POL-2002": policy,
    "GET /api/customers/CUS-3002/claims": history,
  };
  const fetchMock = stubApi(routes);
  render(
    <MemoryRouter initialEntries={["/claims/CLM-1002"]}>
      <App />
    </MemoryRouter>,
  );
  return { routes, fetchMock };
}

const reads: Step[] = [
  {
    step_id: 4,
    thread_id: "t-1",
    kind: "read",
    content: "Manual section 9: Repeat claims\n\nCheck the customer's history.",
    created_at: decidedAt,
  },
  {
    step_id: 5,
    thread_id: "t-1",
    kind: "read",
    content: "Wording section 5: Baggage\n\nWe pay for lost bags.",
    created_at: decidedAt,
  },
  {
    step_id: 6,
    thread_id: "t-1",
    kind: "read",
    content: "Manual section 9: Repeat claims\n\nCheck the customer's history.",
    created_at: decidedAt,
  },
];

it("lists the sections the agent read, each once", async () => {
  showClaim({ ...claim, status: "in_progress" }, reads);
  const heading = await screen.findByRole("heading", {
    name: "What the agent read",
  });
  const panel = heading.closest("section");
  if (!panel) throw new Error("No read panel");
  const items = await within(panel).findAllByRole("listitem");
  expect(
    items.map((item) => item.querySelector("summary")?.textContent),
  ).toEqual(["Wording section 5: Baggage", "Manual section 9: Repeat claims"]);
  expect(items[0].querySelector("p")?.textContent).toBe(
    "We pay for lost bags.",
  );
  const labels = screen
    .getAllByText("Read")
    .map((label) => label.closest("summary")?.textContent);
  expect(labels).toEqual([
    "Read Manual section 9: Repeat claims",
    "Read Wording section 5: Baggage",
    "Read Manual section 9: Repeat claims",
  ]);
});

it("says when the agent hasn't read anything", async () => {
  showClaim(claim);
  expect(await screen.findByText(/No sections yet/)).toBeDefined();
});

it("shows a claim's failures and the last reason", async () => {
  showClaim({
    ...claim,
    status: "left_for_handler",
    failures: 2,
    failure: "TimeoutError: The provider timed out",
  });
  expect(
    await screen.findByText(
      "Failed twice. Last reason: TimeoutError: The provider timed out",
    ),
  ).toBeDefined();
  expect(screen.getByText("Left for a handler")).toBeDefined();
  expect(
    screen.getByText(/The agent couldn't decide this claim/),
  ).toBeDefined();
});

it("shows a claim that failed once", async () => {
  showClaim({ ...claim, failures: 1, failure: "No decision" });
  expect(
    await screen.findByText("Failed once. Last reason: No decision"),
  ).toBeDefined();
});

async function decisionPanel() {
  const heading = await screen.findByRole("heading", { name: "Decision" });
  const panel = heading.closest("section");
  if (!panel) throw new Error("The decision heading has no panel");
  return within(panel);
}

const approval: Decision = {
  decision: "approve",
  payout: 420,
  section: "Section 5, Baggage and Personal Effects",
  reason: "The suitcase was lost by the carrier.",
  decided_at: decidedAt,
};

const approved: Claim = {
  ...claim,
  status: "decided",
  thread_id: "t-1",
  decision: approval,
  payment: {
    amount: 420,
    paid_at: decidedAt,
    signed_off_by: null,
    signed_off_at: null,
  },
};

const held: Claim = {
  ...approved,
  status: "waiting_for_sign_off",
  decision: { ...approval, payout: 1350 },
  payment: null,
};

it("says when the agent hasn't started", async () => {
  showClaim(claim);
  const panel = await decisionPanel();
  expect(
    panel.getByText("The agent hasn't started on this claim."),
  ).toBeDefined();
  expect(await screen.findByText(/No steps yet/)).toBeDefined();
});

it("says when the agent is working", async () => {
  showClaim({ ...claim, status: "in_progress", thread_id: "t-1" });
  const panel = await decisionPanel();
  expect(panel.getByText("The agent is working on this claim.")).toBeDefined();
});

it("shows an approval and its payment", async () => {
  showClaim(approved, steps);
  const panel = await decisionPanel();
  expect(panel.getByText("Approved")).toBeDefined();
  expect(panel.getAllByText("$420.00")).toHaveLength(2);
  expect(panel.getByText(approval.section)).toBeDefined();
  expect(panel.getByText(approval.reason)).toBeDefined();
  expect(panel.getByText(/^Paid/).textContent).toBe("Paid $420.00");
});

it("shows an approval that hasn't been paid yet", async () => {
  showClaim({ ...approved, payment: null });
  const panel = await decisionPanel();
  expect(panel.getByText("Not paid yet")).toBeDefined();
});

it("says that an evaluation's copy is never paid", async () => {
  showClaim({ ...approved, run_id: 8, payment: null });
  const panel = await decisionPanel();
  expect(panel.getByText(/so it's never paid/)).toBeDefined();
  expect(panel.queryByText("Not paid yet")).toBeNull();
});

it("shows a decline without a payout", async () => {
  showClaim({
    ...approved,
    decision: { ...approval, decision: "decline", payout: 0 },
    payment: null,
  });
  const panel = await decisionPanel();
  expect(panel.getByText("Declined")).toBeDefined();
  expect(panel.queryByText("$0.00")).toBeNull();
  expect(panel.queryByText(/paid/i)).toBeNull();
});

it("shows each kind of step, with results folded", async () => {
  showClaim(approved, steps);
  expect(
    await screen.findByText('get_claim(claim_id="CLM-1002")'),
  ).toBeDefined();
  const result = screen.getAllByText(/^get_claim: /)[0].closest("details");
  expect(result?.open).toBe(false);
  expect(result?.querySelector("summary")?.textContent).toMatch(/\.\.\.$/);
  expect(result?.querySelector("pre")?.textContent).toBe(steps[1].content);
  expect(screen.getByText("Approved and paid.")).toBeDefined();
});

it("shows new steps and the decision as the agent works", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { routes } = showClaim({
    ...claim,
    status: "in_progress",
    thread_id: "t-1",
  });
  expect(await screen.findByText(/No steps yet/)).toBeDefined();

  routes["GET /api/claims/CLM-1002/steps"] = steps.slice(0, 1);
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(screen.getByText('get_claim(claim_id="CLM-1002")')).toBeDefined();

  routes["GET /api/claims/CLM-1002"] = approved;
  routes["GET /api/claims/CLM-1002/steps"] = steps;
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(screen.getByText("Approved and paid.")).toBeDefined();
  expect(screen.getAllByText("Decided").length).toBeGreaterThan(0);
});

it("lets a handler sign off a held payment", async () => {
  const { routes, fetchMock } = showClaim(held);
  const panel = await decisionPanel();
  expect(panel.getByText(/waits for a handler's sign-off/)).toBeDefined();
  expect(panel.getByText("As Dana Whitfield")).toBeDefined();

  const signOff = {
    signed_off_by: "Dana Whitfield",
    signed_off_at: "2026-12-10T14:05:00+00:00",
  };
  const signedOff: Claim = {
    ...held,
    status: "in_progress",
    sign_off: signOff,
  };
  routes["POST /api/claims/CLM-1002/sign-off"] = signedOff;
  routes["GET /api/claims/CLM-1002"] = signedOff;
  fireEvent.click(panel.getByRole("button", { name: "Sign off" }));

  const at = dateTime(signOff.signed_off_at);
  const paying = await panel.findByText(/^Signed off by/);
  expect(paying.textContent).toBe(
    `Signed off by Dana Whitfield at ${at}. The agent is paying the claim.`,
  );
  expect(panel.queryByRole("button")).toBeNull();

  routes["GET /api/claims/CLM-1002"] = {
    ...signedOff,
    status: "decided",
    payment: { amount: 1350, paid_at: decidedAt, ...signOff },
  };
  // Sooner than the page's usual refresh, every 2 seconds.
  const payment = await panel.findByText(/^Paid/, {}, { timeout: 1600 });
  expect(payment.textContent).toBe(
    `Paid $1,350.00, signed off by Dana Whitfield at ${at}`,
  );
  expect(panel.queryByText(/The agent is paying/)).toBeNull();
  const [, init] = fetchMock.mock.calls.find(
    ([path, request]) =>
      path === "/api/claims/CLM-1002/sign-off" && request?.method === "POST",
  ) ?? [undefined, undefined];
  expect(init?.body).toBeUndefined();
  expect(new Headers(init?.headers).get("Authorization")).toBe(
    `Bearer ${TOKEN}`,
  );
});

it("says why a handler can't sign off a payout over the limit", async () => {
  const { routes } = showClaim(held);
  routes["GET /api/signed-in-handler"] = marcus;
  const panel = await decisionPanel();
  expect(
    panel.getByText(/^Marcus Oyelaran, you can't sign off this payout\./),
  ).toBeDefined();
  expect(panel.queryByRole("button")).toBeNull();
});

it("shows why a sign-off was refused", async () => {
  const { routes } = showClaim(held);
  const panel = await decisionPanel();
  routes["POST /api/claims/CLM-1002/sign-off"] = new Refusal(
    409,
    "Claim CLM-1002 is not waiting for sign-off",
  );
  fireEvent.click(panel.getByRole("button", { name: "Sign off" }));
  expect((await panel.findByRole("alert")).textContent).toBe(
    "Claim CLM-1002 is not waiting for sign-off",
  );
});
