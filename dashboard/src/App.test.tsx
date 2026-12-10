import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import {
  Refusal,
  claim,
  history,
  policy,
  run,
  stubApi,
  summary,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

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

it("shows the current run with its to-do list", async () => {
  stubApi({ "GET /api/claims": [summary], "GET /api/runs/latest": run });
  renderAt("/");
  const panel = (
    await screen.findByRole("heading", { name: "Current run" })
  ).closest("section");
  if (!panel) throw new Error("No run panel");
  const shown = within(panel);
  expect(await shown.findByText("Running")).toBeDefined();
  expect(shown.getByText("deepseek/deepseek-v4.1-flash")).toBeDefined();
  expect(shown.getByText("1 of 4 done")).toBeDefined();
  const items = within(shown.getByRole("list", { name: "To-do list" }))
    .getAllByRole("listitem")
    .map((item) => item.textContent);
  expect(items).toEqual([
    "Work CLM-1001Done",
    "Work CLM-1002In progress",
    "Work CLM-1009Left for a handler",
    "Check for missed claimsTo do",
  ]);
  expect(shown.queryByRole("heading", { name: "Summary" })).toBeNull();
});

it("shows a finished run's summary", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/runs/latest": {
      ...run,
      cap: 1,
      status: "finished",
      finished_at: "2026-12-10T14:35:00+00:00",
      summary: "Worked 1 claim: 1 approved.",
      todos: [],
    },
  });
  renderAt("/");
  expect(await screen.findByText("Worked 1 claim: 1 approved.")).toBeDefined();
  expect(screen.getByText("Finished")).toBeDefined();
  expect(screen.getByText("claim")).toBeDefined();
  expect(
    screen.getByText("The agent hasn't written its list yet."),
  ).toBeDefined();
});

it("says when there's no run yet", async () => {
  stubApi({ "GET /api/claims": [summary] });
  renderAt("/");
  expect(await screen.findByText(/No run yet/)).toBeDefined();
});

it("shows an error when the run can't load", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/runs/latest": new Refusal(500, "The run is unavailable"),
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
  expect(fetchMock).toHaveBeenCalledTimes(1);
  vi.useRealTimers();
});

it("shows other errors loading a claim", async () => {
  stubApi({ "GET /api/claims/CLM-1002": new Refusal(500, "Server error") });
  renderAt("/claims/CLM-1002");
  expect((await screen.findByRole("alert")).textContent).toBe("Server error");
});

it("shows the agent's instructions read only", async () => {
  stubApi({
    "GET /api/instructions": {
      queue: "# Running the queue",
      claim: "# Working a claim",
    },
  });
  renderAt("/instructions");
  expect(await screen.findByText("# Running the queue")).toBeDefined();
  expect(screen.getByText("# Working a claim")).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Running the queue" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when a page doesn't exist", () => {
  stubApi({});
  renderAt("/nowhere");
  expect(screen.getByText("Page not found")).toBeDefined();
});
