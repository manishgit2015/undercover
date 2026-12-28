import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";
import { App } from "./App";
import type { Round, RoundEvaluation } from "./api";
import { verdict, whatsHappening } from "./rounds";
import {
  Refusal,
  type Routes,
  firstVersion,
  heldOut,
  marcus,
  platformSettings,
  proposal,
  recipe,
  round,
  stubApi,
} from "./testing";

const ROUNDS = "GET /api/rounds";

const usual: Routes = {
  [ROUNDS]: [],
  "GET /api/version-scores": [],
  "GET /api/configurations": [firstVersion],
  "GET /api/recipes": [recipe],
  "GET /api/settings": platformSettings,
};

async function open(given: Routes = {}) {
  const routes = { ...usual, ...given };
  const fetchMock = stubApi(routes);
  render(
    <MemoryRouter initialEntries={["/improvement"]}>
      <App />
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { name: "Rounds so far" });
  return { fetchMock, routes };
}

const press = (name: string) => {
  fireEvent.click(screen.getByRole("button", { name }));
};

const sent = (fetchMock: ReturnType<typeof stubApi>) =>
  fetchMock.mock.calls
    .filter(([path, init]) => init?.method === "POST" && path.startsWith("/"))
    .map(([path, init]) => [path, init?.body]);

const run = (
  run_id: number,
  version: number,
  status: RoundEvaluation["status"] = "finished",
): RoundEvaluation => ({ run_id, version, claim_set: "held_out", status });

const waiting: Round = {
  ...round,
  stage: "change_waiting",
  proposals: [proposal],
};
const PROPOSAL = "GET /api/proposals/5";

it("starts a round, and says so", async () => {
  const { fetchMock } = await open({ "POST /api/rounds/start": {} });
  expect(screen.getByText(/may spend up to \$0\.50/)).toBeDefined();
  expect(screen.getByText("No round yet.")).toBeDefined();
  expect(screen.getByText(/^No version has been scored/)).toBeDefined();
  press("Start a round");
  expect((await screen.findByRole("status")).textContent).toMatch(
    /^Started at /,
  );
  expect(sent(fetchMock)).toEqual([["/api/rounds/start", undefined]]);
});

it("shows why a round can't start", async () => {
  const reason = "A dispatch is running. Wait for it to finish.";
  await open({ "POST /api/rounds/start": new Refusal(409, reason) });
  press("Start a round");
  expect((await screen.findByRole("alert")).textContent).toBe(reason);
});

it("says what's happening at every stage", () => {
  const evaluating: Round = {
    ...round,
    stage: "evaluating",
    version: 2,
    planned: 3,
  };
  const said = (given: Round) => whatsHappening(given);
  expect(
    said({
      ...round,
      stage: "first_evaluations",
      planned: 3,
      evaluations: [run(4, 1, "running")],
    }),
  ).toMatch(/Evaluation 1 of 3 is running\.$/);
  expect(said({ ...round, stage: "first_evaluations" })).toMatch(
    /still needs\.$/,
  );
  expect(said(round)).toMatch(/working on a change/);
  expect(said(waiting)).toMatch(/Nothing changes until it's approved/);
  expect(said(evaluating)).toMatch(/The evaluations are starting\.$/);
  const two = [run(4, 1), run(5, 2), run(6, 2)];
  expect(said({ ...evaluating, evaluations: two })).toMatch(
    /Evaluation 2 of 3 has ended\.$/,
  );
  expect(said({ ...round, version: 2 })).toMatch(/^Version 2 is approved/);
  expect(said({ ...round, version: 2, kept: true })).toMatch(
    /^Our rule has decided/,
  );
  expect(said({ ...round, stage: "recipe_waiting" })).toMatch(/new recipe/);
  const why = "It improved accuracy by more than the noise.";
  expect(
    said({ ...round, stage: "finished", version: 2, kept: true, why }),
  ).toBe(`Finished. Version 2: kept. ${why}`);
  expect(
    said({ ...round, stage: "stopped", ended_why: "It was restarted." }),
  ).toBe("Stopped. It was restarted. No change tried.");
});

it("says what became of the version a round tried", () => {
  expect(verdict(round)).toBe("No verdict yet");
  expect(verdict({ ...round, stage: "stopped" })).toBe("No change tried");
  expect(verdict({ ...round, version: 2 })).toBe("No verdict yet");
  expect(verdict({ ...round, version: 2, kept: true })).toBe("Kept");
  expect(verdict({ ...round, version: 2, kept: false })).toBe("Rolled back");
  expect(verdict({ ...round, version: 2, stage: "stopped" })).toBe(
    "Rolled back without a verdict",
  );
});

it("follows a round without a reload", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { routes } = await open({
    [ROUNDS]: [
      {
        ...round,
        stage: "first_evaluations",
        planned: 3,
        evaluations: [run(4, 1, "running")],
      },
    ],
  });
  expect(screen.getByText(/Evaluation 1 of 3 is running/)).toBeDefined();
  expect(screen.queryByRole("button", { name: "Start a round" })).toBeNull();
  stubApi({ ...routes, [ROUNDS]: [waiting], [PROPOSAL]: proposal });
  await act(() => vi.advanceTimersByTimeAsync(2100));
  expect(
    await screen.findByRole("heading", { name: "Proposed change" }),
  ).toBeDefined();
});

it("approves a change after asking", async () => {
  const { fetchMock } = await open({
    [ROUNDS]: [waiting],
    [PROPOSAL]: proposal,
    "POST /api/proposals/5/decide": {},
  });
  await screen.findByText("low to medium");
  const lines = screen.getByRole("table", {
    name: "Changes to the instructions",
  });
  expect(lines.textContent).toBe("9−Be quick.9+Check the receipts.");
  press("Approve");
  const dialog = screen.getByRole("dialog", { name: "Approve this change?" });
  expect(dialog.textContent).toMatch(/evaluated three times/);
  expect(sent(fetchMock)).toEqual([]);
  press("Approve the change");
  await waitFor(() => {
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  expect(sent(fetchMock)).toEqual([
    [
      "/api/proposals/5/decide",
      JSON.stringify({ approved: true, reason: null }),
    ],
  ]);
});

it("needs a reason to reject, which a refresh doesn't disturb", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { fetchMock } = await open({
    [ROUNDS]: [waiting],
    [PROPOSAL]: proposal,
    "POST /api/proposals/5/decide": {},
  });
  await screen.findByText("low to medium");
  press("Reject");
  const box = screen.getByLabelText<HTMLTextAreaElement>(/^Why it's rejected/);
  expect(box.checkValidity()).toBe(false);
  fireEvent.change(box, { target: { value: "  " } });
  expect(box.checkValidity()).toBe(false);
  fireEvent.change(box, { target: { value: "It's too long " } });
  expect(box.checkValidity()).toBe(true);
  const loads = () =>
    fetchMock.mock.calls.filter(([path]) => path === "/api/rounds").length;
  const before = loads();
  await act(() => vi.advanceTimersByTimeAsync(4100));
  expect(loads()).toBeGreaterThan(before);
  expect(screen.getByLabelText(/^Why it's rejected/)).toBe(box);
  expect(box.value).toBe("It's too long ");
  press("Reject the change");
  await waitFor(() => {
    expect(sent(fetchMock)).toEqual([
      [
        "/api/proposals/5/decide",
        JSON.stringify({ approved: false, reason: "It's too long" }),
      ],
    ]);
  });
});

it("shows a proposed recipe with the same kind of diff", async () => {
  const change = proposal.change;
  await open({
    [ROUNDS]: [
      {
        ...waiting,
        stage: "recipe_waiting",
        proposals: [{ ...proposal, kind: "recipe" }],
      },
    ],
    [PROPOSAL]: {
      ...proposal,
      kind: "recipe",
      change: null,
      recipe: { based_on: 1, lines: change?.lines },
    },
  });
  expect(
    await screen.findByRole("table", { name: "Changes to the recipe" }),
  ).toBeDefined();
  press("Approve");
  expect(screen.getByRole("dialog").textContent).toMatch(/from the next round/);
});

it("shows the verdict as soon as there is one", async () => {
  const why = "It improved accuracy by more than the noise.";
  await open({ [ROUNDS]: [{ ...round, version: 2, kept: true, why }] });
  expect(screen.getByText("Version 2: kept.")).toBeDefined();
  expect(screen.getAllByText(new RegExp(why))).toHaveLength(2);
});

it("stops a round after asking", async () => {
  const { fetchMock } = await open({
    [ROUNDS]: [round],
    "POST /api/rounds/2/stop": {},
  });
  press("Stop the round");
  const dialog = screen.getByRole("dialog", { name: "Stop round 2?" });
  fireEvent.click(
    within(dialog).getByRole("button", { name: "Stop the round" }),
  );
  await waitFor(() => {
    expect(sent(fetchMock)).toEqual([["/api/rounds/2/stop", undefined]]);
  });
});

it("tells Marcus what he can't do, and why", async () => {
  await open({
    "GET /api/signed-in-handler": marcus,
    [ROUNDS]: [waiting],
    [PROPOSAL]: proposal,
  });
  const told = await screen.findByText(
    /^Marcus Oyelaran, you can't approve or reject this change, or stop the round\./,
  );
  expect(told.textContent).toMatch(
    /Only a handler who can sign off payouts over the approval limit/,
  );
  for (const name of ["Stop the round", "Approve", "Reject"])
    expect(screen.queryByRole("button", { name })).toBeNull();
});

it("doesn't offer Marcus a start", async () => {
  await open({ "GET /api/signed-in-handler": marcus });
  expect(screen.queryByRole("button", { name: "Start a round" })).toBeNull();
});

it("keeps everything about a finished round", async () => {
  const decided = {
    decided_by: "Dana Whitfield",
    decided_at: "2026-12-28T10:06:00+00:00",
  };
  await open({
    [ROUNDS]: [
      {
        ...round,
        round_id: 3,
        stage: "stopped",
        stopped_by: "Dana Whitfield",
        ended_why: "Dana Whitfield stopped it.",
        ended_at: "2026-12-28T12:00:00+00:00",
        proposals: [{ ...proposal, proposal_id: 9 }],
      },
      {
        ...round,
        stage: "finished",
        ended_at: "2026-12-28T11:00:00+00:00",
        version: 2,
        new_recipe: 2,
        after: { ...heldOut, accuracy: 0.8, grade: null },
        kept: false,
        why: "It got worse on accuracy by more than the tolerance.",
        proposals: [
          {
            ...proposal,
            ...decided,
            proposal_id: 4,
            approved: false,
            rejection: "Too long",
          },
          { ...proposal, ...decided, approved: true },
          { ...proposal, proposal_id: 6, kind: "recipe" },
        ],
      },
    ],
  });
  const rounds = within(screen.getByRole("list", { name: "Rounds" }));
  const names = rounds
    .getAllByText(/^Round \d$/)
    .map((name) => name.textContent);
  expect(names).toEqual(["Round 3", "Round 2"]);
  const scores = rounds.getByRole("table", {
    name: "Held-out scores of round 2",
  });
  const rows = within(scores)
    .getAllByRole("row")
    .slice(1)
    .map((row) => within(row).getAllByRole("cell"))
    .map((cells) => cells.map((cell) => cell.textContent));
  expect(rows).toEqual([
    ["Accuracy", "88%", "80%", "60%", "7 points", "10 points"],
    ["Grade", "1.62", "Not graded", "1.00", "0.15", "0.15"],
    ["Cost per claim", "$0.0021", "$0.0021", "None", "15%", "100%"],
    ["Time per claim", "24 s", "24 s", "None", "15%", "25%"],
  ]);
  expect(rounds.getByText(/^Rolled back\. It got worse on/)).toBeDefined();
  const proposed = rounds
    .getAllByRole("list", { name: "Proposals of round 2" })
    .flatMap((list) => within(list).getAllByRole("listitem"))
    .map((item) => item.textContent);
  expect(proposed[0]).toMatch(/Rejected by Dana Whitfield, .*: Too long$/);
  expect(proposed[1]).toMatch(/Approved by Dana Whitfield, /);
  expect(proposed[2]).toMatch(/^New recipe.*Never decided$/);
  expect(rounds.getAllByText("No change tried")).toHaveLength(1);
  expect(rounds.getByText("Dana Whitfield stopped it.")).toBeDefined();
  expect(screen.getByText("Round 3:").parentElement?.textContent).toBe(
    "Round 3: Stopped. Dana Whitfield stopped it. No change tried.",
  );
});

it("charts each version's held-out accuracy and grade", async () => {
  await open({
    "GET /api/version-scores": [
      { version: 1, evaluation: null, held_out: heldOut },
      { version: 2, evaluation: null, held_out: { ...heldOut, grade: null } },
      { version: 3, evaluation: heldOut, held_out: null },
    ],
    "GET /api/configurations": [
      firstVersion,
      { ...firstVersion, version: 2, current: false, kept: false },
      { ...firstVersion, version: 3, current: false, kept: null },
    ],
  });
  const accuracy = screen.getByRole("img", { name: /^Accuracy/ });
  expect(accuracy.getAttribute("aria-label")).toBe(
    "Accuracy on the held-out set: version 1 88%, version 2 88%. The objective is 60%.",
  );
  expect(accuracy.textContent).toMatch(/Rolled back/);
  expect(
    screen.getByRole("img", { name: /version 2 Not graded/ }),
  ).toBeDefined();
});

it("shows a recipe's text and what it changed", async () => {
  const second = {
    ...recipe,
    version: 2,
    recipe: "1. Read everything.",
    approved_by: "Dana Whitfield",
    approved_at: "2026-12-28T10:00:00+00:00",
  };
  await open({
    "GET /api/recipes": [second, recipe],
    "GET /api/recipes/2/diff": {
      based_on: 1,
      lines: proposal.change?.lines,
    },
  });
  const recipes = screen.getByRole("list", { name: "Recipes" });
  const newest = within(recipes)
    .getAllByRole<HTMLDetailsElement>("group")
    .slice(0, 1);
  expect(newest).toHaveLength(1);
  expect(newest.map((entry) => entry.textContent).join("")).toMatch(
    /Approved by Dana Whitfield/,
  );
  for (const entry of newest) {
    entry.open = true;
    fireEvent(entry, new Event("toggle"));
  }
  expect(
    await screen.findByRole("table", { name: "Changes in version 2" }),
  ).toBeDefined();
});
