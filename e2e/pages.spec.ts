import { expect, test } from "./signed-in";

test("the queue lists every claim", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  const queue = page.getByRole("table", { name: "Claims" });
  await expect(queue.locator("tbody tr")).toHaveCount(25);
  const last = queue.getByRole("row").filter({ hasText: "CLM-1025" });
  await expect(last.getByText("Waiting")).toBeVisible();
});

test("the queue follows the brand in dark mode", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  const background = await page.evaluate(
    () => getComputedStyle(document.body).backgroundColor,
  );
  expect(background).toBe("rgb(4, 35, 46)");
  const run = page.locator("section", {
    has: page.getByRole("heading", { name: "Latest dispatch" }),
  });
  await expect(run).toBeVisible();
  const panel = await run.evaluate((element) => {
    const style = getComputedStyle(element);
    return [style.backgroundColor, style.color, style.borderRadius];
  });
  expect(panel).toEqual(["rgb(0, 0, 0)", "rgb(205, 216, 219)", "16px"]);
});

test("a claim opens from the queue", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page).toHaveURL("/claims/CLM-1001");
  await expect(page.getByText(/My flight home from Rome/)).toBeVisible();
  await expect(
    page.getByText("Hotel Aurelia Fiumicino", { exact: false }),
  ).toBeVisible();
  await expect(page.getByText("POL-2001")).toBeVisible();
});

test("the header opens the configuration", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Configuration" }).click();
  await expect(page).toHaveURL("/configuration");
  await expect(
    page.getByRole("heading", { name: "In use now: version 1" }),
  ).toBeVisible();
  await expect(page.getByText(/Use `list_sections`/)).toBeVisible();
});

test("a setting changes after a confirmation", async ({ page }) => {
  await page.goto("/settings");
  const limit = page.getByLabel("Spending limit for each round");
  await expect(limit).toHaveValue("0.5");
  await limit.fill("0.75");
  await page.getByRole("button", { name: "Save changes" }).click();
  const dialog = page.getByRole("dialog", { name: "Change the settings?" });
  await expect(dialog).toContainText("$0.50 to $0.75");
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await page.getByRole("button", { name: "Save changes" }).click();
  await dialog.getByRole("button", { name: "Change the settings" }).click();
  const change = page.getByRole("table", { name: "Changes" });
  await expect(change).toContainText("Dana Whitfield");
  await expect(limit).toHaveValue("0.75");
});

test("the theme switches, and is there as soon as the page loads", async ({
  page,
}) => {
  const background = () =>
    page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/settings");
  await page.getByRole("radio", { name: "Dark" }).check();
  expect(await background()).toBe("rgb(4, 35, 46)");
  // The page's own scripts, which run after its first paint, never load.
  await page.route("**/src/main.tsx", (route) => route.abort());
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.unroute("**/src/main.tsx");
  await page.reload();
  await page.getByRole("radio", { name: "Light" }).check();
  await page.emulateMedia({ colorScheme: "dark" });
  expect(await background()).toBe("rgb(240, 244, 245)");
});
