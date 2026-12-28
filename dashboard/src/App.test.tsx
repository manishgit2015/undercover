import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";
import { App } from "./App";
import {
  Refusal,
  claim,
  dispatch,
  history,
  policy,
  stubApi,
  summary,
} from "./testing";

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

it("shows the queue with counts by state", async () => {
  stubApi({
    "GET /api/claims": [
      summary,
      {
        ...summary,
        claim_id: "CLM-1003",
        status: "decided",
        decision: "approve",
        payout: 420,
      },
      { ...summary, claim_id: "CLM-1004", status: "left_for_handler" },
    ],
  });
  renderAt("/");
  const link = await screen.findByRole("link", { name: "CLM-1002" });
  expect(link.getAttribute("href")).toBe("/claims/CLM-1002");
  expect(screen.getByLabelText("Waiting: 1")).toBeDefined();
  expect(screen.getByLabelText("Decided: 1")).toBeDefined();
  expect(screen.getByLabelText("In progress: 0")).toBeDefined();
  expect(screen.getByLabelText("Left for a handler: 1")).toBeDefined();
  const left = screen.getByRole("row", { name: /CLM-1004/ });
  expect(within(left).getByText("Left for a handler")).toBeDefined();
  const row = screen.getByRole("row", { name: /CLM-1003/ });
  expect(within(row).getByText("Approved")).toBeDefined();
  expect(within(row).getByText("$420.00")).toBeDefined();
  expect(screen.getAllByText("$1,150.00")).toHaveLength(3);
  expect(screen.getAllByText("Jul 20, 2026")).toHaveLength(3);
});

async function runPanel() {
  const panel = (
    await screen.findByRole("heading", { name: "Latest dispatch" })
  ).closest("section");
  if (!panel) throw new Error("No run panel");
  return within(panel);
}

it("shows a running dispatch with each claim, the cost and the time", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/dispatches/latest": dispatch,
  });
  renderAt("/");
  const panel = await runPanel();
  expect(await panel.findByText("Running")).toBeDefined();
  expect(panel.getByText("openai/gpt-6-luna")).toBeDefined();
  expect(panel.getByText("$0.0062")).toBeDefined();
  const claims = within(
    panel.getByRole("list", { name: "The dispatch's claims" }),
  );
  expect(claims.getAllByRole("listitem").map((c) => c.textContent)).toEqual([
    "CLM-1001Approved$0.0041, 1 min 35 s",
    "CLM-1002In progress$0.0021, 21 s",
    "CLM-1009In progressNot reported, 3 s",
    "CLM-1010Waiting",
  ]);
  expect(panel.queryByRole("heading", { name: "Summary" })).toBeNull();
});

it("shows a finished dispatch's summary from the records", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/dispatches/latest": {
      ...dispatch,
      status: "finished",
      finished_at: "2026-12-27T14:06:35+00:00",
      seconds: 95,
      summary: {
        approved: 2,
        declined: 1,
        referred: 3,
        waiting_for_sign_off: [
          { claim_id: "CLM-1003", payout: 1350 },
          { claim_id: "CLM-1004", payout: 2000 },
        ],
        left_for_handler: ["CLM-1006"],
        in_progress: [],
        waiting: [],
      },
    },
  });
  renderAt("/");
  const panel = await runPanel();
  expect(
    await panel.findByText("2 approved, 1 declined and 3 referred."),
  ).toBeDefined();
  expect(panel.getByText("Finished")).toBeDefined();
  expect(panel.getByText("1 min 35 s")).toBeDefined();
  const held = panel.getByText("Waiting for a sign-off").nextElementSibling;
  expect(held?.textContent).toBe("CLM-1003 ($1,350.00), CLM-1004 ($2,000.00)");
  expect(
    panel.getByRole("link", { name: "CLM-1006" }).getAttribute("href"),
  ).toBe("/claims/CLM-1006");
  expect(panel.queryByText("Still in progress")).toBeNull();
});

async function startDispatch(agents: string) {
  const panel = await runPanel();
  const field = panel.getByLabelText<HTMLInputElement>("Claim agents at once");
  expect(field.value).toBe("3");
  fireEvent.change(field, { target: { value: agents } });
  fireEvent.click(panel.getByRole("button", { name: "Start a dispatch" }));
  return panel;
}

it("starts a dispatch with the number of claim agents chosen", async () => {
  const fetchMock = stubApi({
    "GET /api/claims": [summary],
    "POST /api/dispatches/start": { agents: 12 },
  });
  renderAt("/");
  const panel = await startDispatch("12");
  expect((await panel.findByRole("status")).textContent).toMatch(
    /^Started at .+ It appears here in a few seconds\.$/,
  );
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
  expect(call?.[0]).toBe("/api/dispatches/start");
  expect(call?.[1]?.body).toBe('{"agents":12}');
});

it("shows why a dispatch wasn't started", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "POST /api/dispatches/start": new Refusal(409, "The agent is busy."),
  });
  renderAt("/");
  const panel = await startDispatch("3");
  expect((await panel.findByRole("alert")).textContent).toBe(
    "The agent is busy.",
  );
});

it("starts no dispatch with more than 25 claim agents", async () => {
  const fetchMock = stubApi({ "GET /api/claims": [summary] });
  renderAt("/");
  await startDispatch("26");
  expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(
    false,
  );
});

it("says when there's no dispatch yet", async () => {
  stubApi({ "GET /api/claims": [summary] });
  renderAt("/");
  expect(await screen.findByText("No dispatch yet.")).toBeDefined();
});

it("shows an error when the dispatch can't load", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/dispatches/latest": new Refusal(500, "The run is unavailable"),
  });
  renderAt("/");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The run is unavailable",
  );
});

it("shows an error when the queue can't load", async () => {
  stubApi({ "GET /api/claims": new Refusal(500, "The backend is down") });
  renderAt("/");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The backend is down",
  );
});

it("shows a claim in full", async () => {
  stubApi({
    "GET /api/claims/CLM-1002": claim,
    "GET /api/policies/POL-2002": policy,
    "GET /api/customers/CUS-3002/claims": history,
  });
  renderAt("/claims/CLM-1002");
  expect(await screen.findByText(claim.story)).toBeDefined();
  expect(
    screen.getByRole("heading", { name: claim.summary, level: 1 }),
  ).toBeDefined();
  expect(screen.getByText("Wool suit")).toBeDefined();
  const total = screen.getByRole("rowheader", { name: "Total" }).closest("tr");
  expect(total?.textContent).toContain("$1,150.00");
  expect(screen.getByText("One checked bag not delivered.")).toBeDefined();
  expect(screen.getByText("Carrier report")).toBeDefined();
  expect(await screen.findByText("Premium")).toBeDefined();
  expect(screen.getByText("Electronics Plus")).toBeDefined();
  expect(
    screen.getByText("Prague, Czech Republic, Jun 20, 2026 to Jun 30, 2026"),
  ).toBeDefined();
  expect(
    await screen.findByText("Checked bag arrived 30 hours late in Lisbon"),
  ).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
});

it("shows a policy without add-ons and a customer with no earlier claims", async () => {
  stubApi({
    "GET /api/claims/CLM-1002": claim,
    "GET /api/policies/POL-2002": { ...policy, add_ons: [] },
    "GET /api/customers/CUS-3002/claims": [],
  });
  renderAt("/claims/CLM-1002");
  expect(await screen.findByText("None")).toBeDefined();
  expect(await screen.findByText("No earlier claims")).toBeDefined();
});

it("says when a claim doesn't exist, and stops asking for it", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = stubApi({});
  renderAt("/claims/CLM-9999");
  expect(await screen.findByText("Claim not found")).toBeDefined();
  await vi.advanceTimersByTimeAsync(5000);
  const asked = fetchMock.mock.calls.map(([path]) => path);
  expect(asked.filter((path) => path.startsWith("/api/claims"))).toEqual([
    "/api/claims/CLM-9999",
  ]);
});

it("shows other errors loading a claim", async () => {
  stubApi({ "GET /api/claims/CLM-1002": new Refusal(500, "Server error") });
  renderAt("/claims/CLM-1002");
  expect((await screen.findByRole("alert")).textContent).toBe("Server error");
});

it("shows the agent's instructions read only", async () => {
  stubApi({
    "GET /api/instructions": { claim: "# Working a claim" },
  });
  renderAt("/instructions");
  expect(await screen.findByText("# Working a claim")).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  const page = within(screen.getByRole("main"));
  expect(page.queryByRole("textbox")).toBeNull();
  expect(page.queryByRole("button")).toBeNull();
});

it("says when a page doesn't exist", async () => {
  stubApi({});
  renderAt("/nowhere");
  expect(await screen.findByText("Page not found")).toBeDefined();
});
