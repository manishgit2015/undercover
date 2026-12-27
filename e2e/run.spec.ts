import { type APIRequestContext, expect, test } from "@playwright/test";

// These tests play the agent's part in a run by calling the API, and watch the
// dashboard follow it without a reload.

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
    { agents: 4, model: "e2e-model", reasoning_effort: "none" },
  );
  await expect(panel.getByText("Running")).toBeVisible();
  await expect(panel.getByText("e2e-model")).toBeVisible();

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
