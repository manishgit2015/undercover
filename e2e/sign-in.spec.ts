import { expect, test } from "@playwright/test";
import { DANA, MARCUS, PASSWORD, signIn } from "./signed-in";

test("a handler signs in with the keyboard alone, and signs out", async ({
  page,
}) => {
  await page.goto("/scoreboard");
  const email = page.getByLabel("Email address");
  await expect(email).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(email).toBeFocused();
  await page.keyboard.type(DANA);
  await page.keyboard.press("Tab");
  await page.keyboard.type("not-the-password");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toHaveText(
    "That email address or password isn't right.",
  );

  await page.getByLabel("Password").fill(PASSWORD);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Scoreboard" })).toBeVisible();
  await expect(page.getByText("Dana Whitfield")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Scoreboard" })).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("a handler who can't sign off over the limit is told why", async ({
  page,
  request,
}) => {
  const claim = "/api/claims/CLM-1022";
  await request.post(`${claim}/start`, { data: { thread_id: "e2e-5" } });
  const decided = await request.post(`${claim}/decision`, {
    data: {
      decision: "approve",
      payout: 1100,
      section: "Section 5, Baggage and Personal Effects",
      reason: "The loss is covered.",
    },
  });
  expect(decided.ok()).toBe(true);

  await page.goto("/claims/CLM-1022");
  await signIn(page, MARCUS);
  await expect(
    page.getByText("Marcus Oyelaran, you can't sign off this payout.", {
      exact: false,
    }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign off" })).toHaveCount(0);
});
