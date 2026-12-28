import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it } from "vitest";
import { App } from "./App";
import { changes, fromForm, toForm } from "./settings";
import {
  Refusal,
  type Routes,
  marcus,
  platformSettings,
  settings,
  stubApi,
} from "./testing";

async function open(routes: Routes = {}) {
  const fetchMock = stubApi({
    "GET /api/settings": platformSettings,
    ...routes,
  });
  render(
    <MemoryRouter initialEntries={["/settings"]}>
      <App />
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { name: "Platform settings" });
  return fetchMock;
}

const input = (label: string) => screen.getByLabelText<HTMLInputElement>(label);

function type(label: string, value: string) {
  fireEvent.change(input(label), { target: { value } });
}

const press = (name: string) => {
  fireEvent.click(screen.getByRole("button", { name }));
};

it("turns the settings into what a handler types, and back", () => {
  const form = toForm(settings);
  expect(form["noise.accuracy"]).toBe("7");
  expect(form["tolerance.cost_per_claim"]).toBe("100");
  expect(form["objectives.grade"]).toBe("1");
  expect(fromForm(form)).toEqual(settings);
  expect(changes(settings, fromForm(form))).toEqual([]);
});

it("shows every setting, and the models with their prices", async () => {
  await open();
  expect(input("Approval limit").value).toBe("1000");
  expect(input("Accuracy, objective").value).toBe("60");
  expect(input("Time per claim, tolerance").value).toBe("25");
  expect(input("Spending limit for each round").value).toBe("0.5");
  expect(input("Claim agents at once").value).toBe("25");
  const model = screen.getByRole("row", { name: /gpt-6-luna/ });
  const cells = within(model).getAllByRole("cell");
  expect(cells.map((cell) => cell.textContent)).toEqual([
    "openai/gpt-6-luna",
    "none, low, medium",
    "$0.10",
    "$0.50",
  ]);
  expect(screen.getByText(/^No change yet/)).toBeDefined();
  expect(
    screen.getByRole<HTMLButtonElement>("button", { name: "Save changes" })
      .disabled,
  ).toBe(true);
});

it("asks before a change, then sends it", async () => {
  const fetchMock = await open({ "PUT /api/settings": {} });
  type("Approval limit", "200");
  type("Accuracy, noise", "12.5");
  press("Save changes");
  const dialog = screen.getByRole("dialog", { name: "Change the settings?" });
  const listed = within(dialog).getAllByRole("listitem");
  expect(listed.map((item) => item.textContent)).toEqual([
    "Approval limit: $1,000.00 to $200.00",
    "Accuracy, noise: 7 points to 12.5 points",
  ]);
  const sent = () =>
    fetchMock.mock.calls.filter(([, init]) => init?.method === "PUT");
  expect(sent()).toHaveLength(0);
  press("Change the settings");
  await waitFor(() => {
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  const [[path, init] = []] = sent();
  expect(path).toBe("/api/settings");
  expect(JSON.parse(init?.body as string)).toEqual({
    ...settings,
    payout_approval_limit: 200,
    noise: { ...settings.noise, accuracy: 0.125 },
  });
});

it("changes nothing when a handler cancels, or undoes what they typed", async () => {
  const fetchMock = await open();
  type("Approval limit", "200");
  press("Save changes");
  press("Cancel");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(input("Approval limit").value).toBe("200");
  press("Undo changes");
  expect(input("Approval limit").value).toBe("1000");
  const methods = fetchMock.mock.calls.map(([, init]) => init?.method);
  expect(methods).not.toContain("PUT");
});

it("keeps the question open with the reason when a change is refused", async () => {
  await open({ "PUT /api/settings": new Refusal(403, "You can't do this") });
  type("Approval limit", "200");
  press("Save changes");
  press("Change the settings");
  const dialog = screen.getByRole("dialog");
  expect((await within(dialog).findByRole("alert")).textContent).toBe(
    "You can't do this",
  );
});

it("shows who changed what, newest first", async () => {
  const { current } = platformSettings;
  const second = {
    ...current,
    settings_id: 2,
    payout_approval_limit: 200,
    changed_by: "Dana Whitfield",
    changed_at: "2026-12-28T10:00:00+00:00",
  };
  const third = { ...second, settings_id: 3, spending_limit: 0.75 };
  await open({
    "GET /api/settings": {
      ...platformSettings,
      current: third,
      earlier: [second, current],
    },
  });
  const rows = within(screen.getByRole("table", { name: "Changes" }))
    .getAllByRole("row")
    .slice(1)
    .map((row) => within(row).getAllByRole("cell")[2]?.textContent);
  expect(rows).toEqual([
    "Spending limit for each round: $0.50 to $0.75",
    "Approval limit: $1,000.00 to $200.00",
  ]);
});

it("shows Marcus the settings read only, with the reason", async () => {
  await open({ "GET /api/signed-in-handler": marcus });
  expect(
    screen.getByText(/^Marcus Oyelaran, you can't change these settings\./),
  ).toBeDefined();
  expect(input("Approval limit").matches(":disabled")).toBe(true);
  expect(input("Grade, tolerance").matches(":disabled")).toBe(true);
  expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
});

it("switches the appearance and remembers it", async () => {
  await open();
  const page = document.documentElement;
  const choice = (name: string) =>
    screen.getByRole<HTMLInputElement>("radio", { name });
  expect(choice("Same as the computer").checked).toBe(true);
  fireEvent.click(choice("Dark"));
  expect(page.dataset.theme).toBe("dark");
  expect(localStorage.getItem("undercover-theme")).toBe("dark");
  fireEvent.click(choice("Same as the computer"));
  expect(page.dataset.theme).toBeUndefined();
  expect(localStorage.getItem("undercover-theme")).toBeNull();
});
