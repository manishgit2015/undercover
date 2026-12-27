import {
  type APIRequestContext,
  type Page,
  expect,
  test,
} from "@playwright/test";

// These tests stand in for the agent by calling the API through the
// dashboard's proxy, and watch the claim page update without a reload.

async function send(request: APIRequestContext, path: string, data: object) {
  const response = await request.post(path, { data });
  expect(response.ok()).toBe(true);
}

// Only the agent's stand-in pays, so a payment shows that the sign-off reached it.
async function expectPaidBySignOff(page: Page, amount: string) {
  const heading = page.locator(".claim-heading");
  await expect(heading.getByText("In progress")).toBeVisible();
  await expect(
    page.getByText(
      /^Signed off by Dana Whitfield at .+ is paying the claim\.$/,
    ),
  ).toBeVisible();
  await expect(heading.getByText("Decided")).toBeVisible({ timeout: 10_000 });
  await expect(
    page.getByText(`Paid ${amount}, signed off by Dana Whitfield at`),
  ).toBeVisible();
}

test("the claim page shows the agent at work", async ({ page, request }) => {
  await page.goto("/claims/CLM-1003");
  const heading = page.locator(".claim-heading");
  await expect(heading.getByText("Waiting")).toBeVisible();
  await expect(page.getByText(/No steps yet/)).toBeVisible();

  await send(request, "/api/claims/CLM-1003/start", { thread_id: "e2e-1" });
  await send(request, "/api/claims/CLM-1003/steps", {
    kind: "tool_call",
    content: 'get_claim(claim_id="CLM-1003")',
  });
  await send(request, "/api/claims/CLM-1003/steps", {
    kind: "tool_result",
    content: 'get_claim: {"claim_id":"CLM-1003"}',
  });
  await expect(heading.getByText("In progress")).toBeVisible();
  await expect(
    page.getByText("The agent is working on this claim."),
  ).toBeVisible();
  await expect(page.getByText('get_claim(claim_id="CLM-1003")')).toBeVisible();
  await expect(
    page.getByText('get_claim: {"claim_id":"CLM-1003"}').first(),
  ).toBeVisible();

  await send(request, "/api/claims/CLM-1003/decision", {
    decision: "approve",
    payout: 500,
    section: "Section 7, Emergency Medical",
    reason: "The treatment was necessary and covered.",
  });
  await send(request, "/api/claims/CLM-1003/payment", { amount: 500 });
  await send(request, "/api/claims/CLM-1003/steps", {
    kind: "message",
    content: "Approved and paid $500.00.",
  });
  await expect(heading.getByText("Decided")).toBeVisible();
  const decision = page.locator("section", {
    has: page.getByRole("heading", { name: "Decision" }),
  });
  await expect(decision.getByText("Approved")).toBeVisible();
  await expect(decision.getByText("Paid $500.00")).toBeVisible();
  await expect(page.getByText("Approved and paid $500.00.")).toBeVisible();
});

test("a handler signs off a payout over the limit", async ({
  page,
  request,
}) => {
  await send(request, "/api/claims/CLM-1020/start", { thread_id: "e2e-2" });
  await send(request, "/api/claims/CLM-1020/decision", {
    decision: "approve",
    payout: 1350,
    section: "Section 5, Baggage and Personal Effects",
    reason: "The loss is covered.",
  });
  const refused = await request.post("/api/claims/CLM-1020/payment", {
    data: { amount: 1350 },
  });
  expect(refused.status()).toBe(403);

  await page.goto("/claims/CLM-1020");
  await expect(
    page.locator(".claim-heading").getByText("Waiting for sign-off"),
  ).toBeVisible();
  await page.getByRole("combobox", { name: "Handler" }).selectOption({
    label: "Dana Whitfield",
  });
  await page.getByRole("button", { name: "Sign off" }).click();
  await expectPaidBySignOff(page, "$1,350.00");
});

test("a handler signs off with the keyboard alone", async ({
  page,
  request,
}) => {
  await send(request, "/api/claims/CLM-1021/start", { thread_id: "e2e-3" });
  await send(request, "/api/claims/CLM-1021/decision", {
    decision: "approve",
    payout: 1200,
    section: "Section 5, Baggage and Personal Effects",
    reason: "The loss is covered.",
  });

  await page.goto("/claims/CLM-1021");
  const handler = page.getByRole("combobox", { name: "Handler" });
  await expect(handler).toBeVisible();
  await expect(async () => {
    await page.keyboard.press("Tab");
    await expect(handler).toBeFocused({ timeout: 100 });
  }).toPass({ timeout: 10_000 });
  await page.keyboard.press("ArrowDown");
  await expect(handler).toHaveValue("HND-01");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Sign off" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expectPaidBySignOff(page, "$1,200.00");
});

test("the claim page lists the sections the agent read", async ({
  page,
  request,
}) => {
  await send(request, "/api/claims/CLM-1005/start", { thread_id: "e2e-4" });
  await page.goto("/claims/CLM-1005");
  const panel = page.locator("section", {
    has: page.getByRole("heading", { name: "What the agent read" }),
  });
  await expect(panel.getByText(/No sections yet/)).toBeVisible();

  await send(request, "/api/claims/CLM-1005/steps", {
    kind: "read",
    content: "Manual section 9: Repeat claims\n\nCheck the claim history.",
  });
  await expect(
    panel.getByText("Manual section 9: Repeat claims"),
  ).toBeVisible();
  await panel.getByText("Manual section 9: Repeat claims").click();
  await expect(panel.getByText("Check the claim history.")).toBeVisible();
  await expect(
    page.locator(".steps").getByText("Manual section 9: Repeat claims"),
  ).toBeVisible();

  await send(request, "/api/claims/CLM-1005/decision", {
    decision: "refer",
    payout: 0,
    section: "Section 5, Baggage and Personal Effects",
    reason: "A third claim in 12 months. Manual section 9.",
  });
});
