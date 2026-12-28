import { type Page, test as base, expect } from "@playwright/test";

export { expect };

export const DANA = "dana.whitfield@undercover.example";
export const MARCUS = "marcus.oyelaran@undercover.example";
// What e2e/auth-stand-in.ts takes for every handler.
export const PASSWORD = "stand-in-password";

export async function signIn(page: Page, email: string) {
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}

// Each test's page starts on the queue, with Dana Whitfield signed in.
export const test = base.extend({
  page: async ({ page }, use) => {
    await page.goto("/");
    await signIn(page, DANA);
    await use(page);
  },
});
