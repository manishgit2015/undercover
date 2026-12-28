import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";
import { App } from "./App";
import {
  Refusal,
  type Routes,
  claim,
  evaluation,
  evaluationClaim,
  stubApi,
} from "./testing";

function open(path: string, routes: Routes) {
  const fetchMock = stubApi(routes);
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  return fetchMock;
}

async function cells(name: RegExp) {
  const row = await screen.findByRole("row", { name });
  return within(row)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
}

it("lists the evaluations with every measure", async () => {
  open("/scoreboard", {
    "GET /api/evaluations": [
      evaluation,
      {
        ...evaluation,
        run_id: 5,
        claim_set: "evaluation",
        tiny: false,
        status: "stopped",
        seconds: null,
        measures: null,
      },
      {
        ...evaluation,
        run_id: 4,
        status: "running",
        seconds: null,
        measures: null,
      },
    ],
  });
  const [first, ...others] = await cells(/Evaluation 8/);
  expect(first).toMatch(/^Evaluation 8.*2026/);
  expect(others).toEqual([
    "Held-out set, tiny five",
    "25",
    "Version 1openai/gpt-6-luna, low reasoning effort",
    "Finished",
    "80%",
    "60%",
    "$1,530.50",
    "92%",
    "1.85",
    "$0.0041",
    "34 s",
    "1 min 10 s",
  ]);
  expect((await cells(/Evaluation 5/)).slice(1)).toEqual([
    "Evaluation set",
    "25",
    "Version 1openai/gpt-6-luna, low reasoning effort",
    "Stopped",
    "Stopped partway, so it has no scores",
  ]);
  expect((await cells(/Evaluation 4/)).at(-1)).toBe("Scored when it finishes");
  const link = screen.getByRole("link", { name: "Evaluation 8" });
  expect(link.getAttribute("href")).toBe("/scoreboard/8");
});

it("starts an evaluation with the claims and the agents chosen", async () => {
  const fetchMock = open("/scoreboard", {
    "GET /api/evaluations": [],
    "POST /api/evaluations/start": {},
  });
  expect(await screen.findByText("No evaluation yet.")).toBeDefined();
  const choose = (name: string, value: string) => {
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
  };
  const start = async () => {
    fireEvent.click(
      screen.getByRole("button", { name: "Start an evaluation" }),
    );
    await screen.findByRole("status");
  };
  await start();
  choose("Claims", "held_out");
  choose("How many", "tiny");
  choose("Claim agents at once", "5");
  await start();
  await vi.waitFor(() => {
    const sent = fetchMock.mock.calls
      .filter(([path]) => path === "/api/evaluations/start")
      .map(([, init]) => JSON.parse(init?.body as string) as unknown);
    expect(sent).toEqual([
      { agents: 3, claim_set: "evaluation", tiny: false },
      { agents: 5, claim_set: "held_out", tiny: true },
    ]);
  });
});

it("shows why an evaluation wasn't started", async () => {
  open("/scoreboard", {
    "GET /api/evaluations": [],
    "POST /api/evaluations/start": new Refusal(503, "The agent is off."),
  });
  fireEvent.click(
    await screen.findByRole("button", { name: "Start an evaluation" }),
  );
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The agent is off.",
  );
});

it("shows an error when the scoreboard can't load", async () => {
  open("/scoreboard", {
    "GET /api/evaluations": new Refusal(500, "The backend is down"),
  });
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The backend is down",
  );
});

const undecided = {
  ...evaluationClaim,
  claim_id: "CLM-1005-8",
  status: "in_progress",
  decision: null,
  payout: null,
  reason: null,
  decision_right: false,
  right: false,
  mistake_cost: 50,
};

it("shows each claim beside the handler's decision, and marks the misses", async () => {
  open("/scoreboard/8", {
    "GET /api/evaluations/8": {
      ...evaluation,
      claims: [
        evaluationClaim,
        {
          ...evaluationClaim,
          claim_id: "CLM-1003-8",
          payout: 400,
          right: false,
          mistake_cost: 20,
        },
        {
          ...evaluationClaim,
          claim_id: "CLM-1004-8",
          decision: "decline",
          payout: 0,
          decision_right: false,
          right: false,
          mistake_cost: 1500,
          grade: null,
        },
        {
          ...undecided,
          grade: { score: 0, letter: "F", same_grounds: 0, same_section: 0 },
          cost: null,
          seconds: null,
        },
      ],
    },
  });
  expect(await cells(/CLM-1002-8/)).toEqual([
    "CLM-1002-8",
    "Right",
    "Approved $420.00",
    "Approved $420.00",
    "The delay was covered.",
    "A 1.90Same grounds: yesSame section: no",
    "",
    "$0.0021",
    "21 s",
  ]);
  const wrongPayout = await cells(/CLM-1003-8/);
  expect([wrongPayout[1], wrongPayout[6]]).toEqual(["Wrong payout", "$20.00"]);
  const wrong = await cells(/CLM-1004-8/);
  expect([wrong[1], wrong[3], wrong[5], wrong[6]]).toEqual([
    "Wrong decision",
    "Declined",
    "Not graded",
    "$1,500.00",
  ]);
  expect(await cells(/CLM-1005-8/)).toEqual([
    "CLM-1005-8",
    "Wrong decision",
    "Approved $420.00",
    "In progress Counts as a referral",
    "",
    "F 0.00Same grounds: noSame section: no",
    "$50.00",
    "",
    "",
  ]);
  const link = screen.getByRole("link", { name: "CLM-1002-8" });
  expect(link.getAttribute("href")).toBe("/claims/CLM-1002-8");
  expect(screen.getByText("Cost of mistakes").nextSibling?.textContent).toBe(
    "$1,530.50",
  );
  expect(screen.getByText("1 min 10 s")).toBeDefined();
  expect(screen.getByText("Average grade, of 3").nextSibling?.textContent).toBe(
    "1.85",
  );
  expect(screen.getByText("Judge's cost").nextSibling?.textContent).toBe(
    "$0.0012",
  );
});

it("scores no undecided claim until the evaluation finishes", async () => {
  const unscored = { ...evaluation, measures: null, claims: [undecided] };
  open("/scoreboard/8", {
    "GET /api/evaluations/8": { ...unscored, status: "running" },
  });
  const row = await cells(/CLM-1005-8/);
  expect([row[1], row[3], row[5], row[6]]).toEqual(["", "In progress", "", ""]);
  expect(screen.getByText("The scores appear when it finishes.")).toBeDefined();
  expect(screen.queryByText("Cost of mistakes")).toBeNull();
  cleanup();

  open("/scoreboard/8", {
    "GET /api/evaluations/8": { ...unscored, status: "stopped" },
  });
  expect(
    await screen.findByText(
      "This evaluation stopped partway, so it has no scores.",
    ),
  ).toBeDefined();
  expect((await cells(/CLM-1005-8/))[1]).toBe("");
});

it("says when an evaluation doesn't exist or can't load", async () => {
  open("/scoreboard/9", {});
  expect(await screen.findByText("Evaluation not found")).toBeDefined();
  cleanup();
  open("/scoreboard/9", {
    "GET /api/evaluations/9": new Refusal(500, "The backend is down"),
  });
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The backend is down",
  );
});

it("shows a held copy with no way to sign it off", async () => {
  open("/claims/CLM-1002-8", {
    "GET /api/claims/CLM-1002-8": {
      ...claim,
      claim_id: "CLM-1002-8",
      run_id: 8,
      status: "waiting_for_sign_off",
      decision: {
        decision: "approve",
        payout: 1350,
        section: "Section 5",
        reason: "The bag was lost.",
        decided_at: "2026-12-27T14:05:46+00:00",
      },
    },
  });
  expect(
    await screen.findByText(/This is an evaluation's copy of a claim/),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
  const link = screen.getByRole("link", { name: "evaluation 8" });
  expect(link.getAttribute("href")).toBe("/scoreboard/8");
  const main = within(screen.getByRole("navigation", { name: "Main" }));
  const marked = main.getByRole("link", { name: "Scoreboard" });
  expect(marked.className).toBe("active");
});

it("shows a copy the agent hasn't decided", async () => {
  open("/claims/CLM-1002-8", {
    "GET /api/claims/CLM-1002-8": {
      ...claim,
      claim_id: "CLM-1002-8",
      run_id: 8,
      status: "in_progress",
    },
  });
  expect(
    await screen.findByText("The agent hasn't decided this claim."),
  ).toBeDefined();
});
