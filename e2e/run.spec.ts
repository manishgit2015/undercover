import { type APIRequestContext } from "@playwright/test";
import { expect, test } from "./signed-in";

// These tests play the agent's part in a run by calling the API, and watch the
// dashboard follow it without a reload. Only one run may go at a time, so they stay in
// one file, whose tests run one after another.

async function send<T>(
  request: APIRequestContext,
  path: string,
  data?: object,
): Promise<T> {
  const response = await request.post(path, { data });
  expect(response.ok()).toBe(true);
  return (await response.json()) as T;
}

const agentsService = "http://127.0.0.1:8003";
const claimsPath = "/api/claims";

test("the queue page follows a dispatch to its summary", async ({
  page,
  request,
}) => {
  await page.goto("/");
  const panel = page.locator("section", {
    has: page.getByRole("heading", { name: "Latest dispatch" }),
  });
  await expect(panel).toBeVisible();

  const { run_id: runId } = await send<{ run_id: number }>(
    request,
    "/api/dispatches",
    { agents: 4 },
  );
  await expect(panel.getByText("Running")).toBeVisible();
  await expect(panel.getByRole("link", { name: "Version 1" })).toBeVisible();

  await send(request, `/api/runs/${String(runId)}/claims`, {
    claim_ids: ["CLM-1006", "CLM-1007"],
  });
  const claims = panel.getByRole("list", { name: "The dispatch's claims" });
  await expect(claims.getByRole("listitem")).toHaveCount(2);

  await send(request, `${claimsPath}/CLM-1006/start`, { thread_id: "e2e-6" });
  const { work_id: workId } = await send<{ work_id: number }>(
    request,
    `${claimsPath}/CLM-1006/work`,
    { run_id: runId },
  );
  await expect(claims.getByText("In progress")).toBeVisible();
  await send(request, `/api/work/${String(workId)}/model-calls`, {
    input_tokens: 4000,
    output_tokens: 100,
    cost: 0.0041,
    seconds: 40,
  });
  await send(request, `${claimsPath}/CLM-1006/decision`, {
    decision: "approve",
    payout: 1500,
    section: "Section 7, Emergency Medical",
    reason: "The treatment was necessary and covered.",
  });
  await send(request, `/api/work/${String(workId)}/finish`, { seconds: 46 });
  await expect(claims.getByText("Waiting for sign-off")).toBeVisible();
  await expect(claims.getByText("$0.0041, 46 s")).toBeVisible();

  await send(request, `/api/runs/${String(runId)}/finish`);
  await expect(panel.getByText("Finished")).toBeVisible();
  await expect(
    panel.getByText("1 approved, 0 declined and 0 referred."),
  ).toBeVisible();
  await expect(panel.getByText("($1,500.00)")).toBeVisible();
});

test("a dispatch started on the queue page reaches the agent", async ({
  page,
  request,
}) => {
  await page.goto("/");
  const agents = page.getByRole("spinbutton", { name: "Claim agents at once" });
  await expect(agents).toHaveValue("3");
  await agents.focus();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("7");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("button", { name: "Start a dispatch" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toHaveText(/^Started at /);

  const started = await request.get(`${agentsService}/started`);
  expect(await started.json()).toContainEqual({
    path: "/dispatches",
    body: { agents: 7 },
  });
});

test("an evaluation started on the scoreboard reaches the agent", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Scoreboard" }).click();
  await page
    .getByRole("combobox", { name: "Claims" })
    .selectOption("Held-out set");
  await page.getByLabel("How many").selectOption("The tiny five");
  await page
    .getByRole("spinbutton", { name: "Claim agents at once" })
    .fill("5");
  await page.getByRole("button", { name: "Start an evaluation" }).click();
  await expect(page.getByRole("status")).toHaveText(/^Started at /);

  const started = await request.get(`${agentsService}/started`);
  expect(await started.json()).toContainEqual({
    path: "/evaluations",
    body: { agents: 5, claim_set: "held_out", tiny: true },
  });
});

test("the scoreboard follows an evaluation to its scores", async ({
  page,
  request,
}) => {
  await page.goto("/scoreboard");
  await expect(page.getByRole("heading", { name: "Scoreboard" })).toBeVisible();

  const { run_id: runId, claim_ids: copies } = await send<{
    run_id: number;
    claim_ids: string[];
  }>(request, "/api/evaluations", {
    agents: 5,
    claim_set: "evaluation",
    tiny: true,
  });
  const row = page.getByRole("row").filter({
    has: page.getByRole("link", { name: `Evaluation ${String(runId)}` }),
  });
  await expect(row.getByText("Running")).toBeVisible();
  await expect(row.getByText("Evaluation set, tiny five")).toBeVisible();

  const [held = ""] = copies;
  for (const copy of copies) {
    await send(request, `${claimsPath}/${copy}/start`, { thread_id: copy });
    await send(request, `${claimsPath}/${copy}/decision`, {
      decision: copy === held ? "approve" : "refer",
      payout: copy === held ? 1500 : 0,
      section: "Section 3, Trip Delay",
      reason: "The papers don't settle it.",
    });
  }
  await send(request, `/api/runs/${String(runId)}/finish`);
  await expect(row.getByText("Finished")).toBeVisible();
  // One of the five was not referred.
  await expect(row.getByText("20%", { exact: true }).first()).toBeVisible();
  await expect(row.getByText("1.80", { exact: true })).toBeVisible();

  await row.getByRole("link", { name: "Evaluation" }).click();
  await expect(page).toHaveURL(`/scoreboard/${String(runId)}`);
  const claims = page.getByRole("table", { name: "The evaluation's claims" });
  await expect(claims.locator("tbody tr")).toHaveCount(5);
  await expect(claims.getByText("Same grounds: yes")).toHaveCount(5);
  await claims.getByRole("link", { name: held }).click();
  await expect(page.getByText(/an evaluation's copy/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign off" })).toHaveCount(0);

  const queue = await (await request.get(claimsPath)).text();
  expect(queue.match(/"claim_id"/g)).toHaveLength(25);
  expect(queue).not.toContain(held);
});

interface Created {
  run_id: number;
  claim_ids: string[];
}

// Records the time and the model's cost of a claim in hand.
async function spend(request: APIRequestContext, claimId: string, run: number) {
  const { work_id: workId } = await send<{ work_id: number }>(
    request,
    `${claimsPath}/${claimId}/work`,
    { run_id: run },
  );
  await send(request, `/api/work/${String(workId)}/model-calls`, {
    input_tokens: 4000,
    output_tokens: 100,
    cost: 0.001,
    seconds: 40,
  });
  await send(request, `/api/work/${String(workId)}/finish`, { seconds: 46 });
}

async function referAll(request: APIRequestContext, evaluation: Created) {
  const { run_id: runId, claim_ids: copies } = evaluation;
  await Promise.all(
    copies.map(async (copy, position) => {
      await send(request, `${claimsPath}/${copy}/start`, { thread_id: copy });
      if (position === 0) await spend(request, copy, runId);
      await send(request, `${claimsPath}/${copy}/decision`, {
        decision: "refer",
        payout: 0,
        section: "Section 3, Trip Delay",
        reason: "The papers don't settle it.",
      });
    }),
  );
  await send(request, `/api/runs/${String(runId)}/finish`);
}

test("a round is started, approved and stopped on the Improvement page", async ({
  page,
  request,
}) => {
  test.slow();
  await page.goto("/");
  await page.getByRole("link", { name: "Improvement" }).click();
  await expect(page).toHaveURL("/improvement");
  await page.getByRole("button", { name: "Start a round" }).click();
  const heading = page.getByRole("heading", { name: /^Round \d+$/ });
  await expect(heading).toBeVisible();
  const rounds = (await (await request.get("/api/rounds")).json()) as {
    round_id: number;
    started_by: string;
  }[];
  const [{ round_id: roundId, started_by: startedBy } = {}] = rounds;
  expect(startedBy).toBe("Dana Whitfield");
  const round = `/api/rounds/${String(roundId)}`;

  const { claim_sets: sets } = await send<{ claim_sets: string[] }>(
    request,
    `${round}/begin-evaluations`,
  );
  expect(sets).toEqual(["evaluation", "held_out", "held_out"]);
  for (const [position, claimSet] of sets.entries()) {
    const evaluation = await send<Created>(request, `${round}/evaluations`, {
      claim_set: claimSet,
    });
    await expect(
      page.getByText(`Evaluation ${String(position + 1)} of 3 is running.`),
    ).toBeVisible();
    await referAll(request, evaluation);
  }
  await send(request, `${round}/scores`);
  await expect(page.getByText(/working on a change/)).toBeVisible();
  await expect(page.getByRole("img", { name: /^Accuracy/ })).toBeVisible();

  const instructions = "Check the receipts, then decide.";
  await send(request, `${round}/change-proposals`, {
    instructions,
    model: "openai/gpt-6-luna",
    reasoning_effort: "medium",
    reason: "Receipts were missed",
  });
  await expect(page.getByText("low to medium")).toBeVisible();
  await expect(
    page.getByRole("table", { name: "Changes to the instructions" }),
  ).toContainText(instructions);

  await page.getByRole("button", { name: "Reject" }).click();
  await page.getByRole("button", { name: "Reject the change" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Approve" }).click();
  await page.getByRole("button", { name: "Approve the change" }).click();
  await expect(page.getByText(/^Version 2 is approved/)).toBeVisible();

  await page.getByRole("button", { name: "Stop the round" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Stop the round" })
    .click();
  await expect(
    page.getByRole("button", { name: "Start a round" }),
  ).toBeVisible();
  const kept = page
    .getByRole("list", { name: "Rounds" })
    .getByRole("listitem")
    .first();
  await expect(kept).toContainText("Rolled back");

  await page.getByRole("link", { name: "Configuration" }).click();
  await expect(
    page.getByRole("heading", { name: "In use now: version 1" }),
  ).toBeVisible();
});
