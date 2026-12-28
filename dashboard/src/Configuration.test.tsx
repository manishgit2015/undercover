import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it } from "vitest";
import { App } from "./App";
import type { ConfigurationDiff } from "./api";
import {
  type Routes,
  dispatch,
  firstVersion,
  heldOut,
  stubApi,
} from "./testing";

const approved = {
  approved_by: "Dana Whitfield",
  approved_at: "2026-12-28T10:00:00+00:00",
  based_on: 1,
};
const versions = [
  { ...firstVersion, ...approved, version: 4, kept: null, current: false },
  {
    ...firstVersion,
    ...approved,
    version: 3,
    instructions: "# Working a claim\nCheck the receipts.",
    reason: "Receipts were missed",
    reasoning_effort: "medium",
  },
  { ...firstVersion, ...approved, version: 2, kept: false, current: false },
  { ...firstVersion, current: false },
];

const diff: ConfigurationDiff = {
  based_on: 1,
  lines: [
    { kind: "gap", text: "", old_line: null, new_line: null },
    { kind: "same", text: "Decide.", old_line: 8, new_line: 8 },
    { kind: "removed", text: "Be quick.", old_line: 9, new_line: null },
    {
      kind: "added",
      text: "Check the receipts.",
      old_line: null,
      new_line: 9,
    },
  ],
  model_before: "openai/gpt-6-luna",
  model_after: "openai/gpt-6-luna",
  reasoning_effort_before: "low",
  reasoning_effort_after: "medium",
};

function open(path: string, routes: Routes) {
  stubApi(routes);
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

it("shows the configuration in use and every version, read only", async () => {
  open("/configuration", {
    "GET /api/configurations": versions,
    "GET /api/version-scores": [
      { version: 1, evaluation: null, held_out: heldOut },
      { version: 3, evaluation: null, held_out: { ...heldOut, grade: null } },
    ],
  });
  expect(
    await screen.findByRole("heading", { name: "In use now: version 3" }),
  ).toBeDefined();
  expect(screen.getByText(/# Working a claim\s+Check/)).toBeDefined();
  const rows = within(screen.getByRole("table", { name: "Versions" }))
    .getAllByRole("row")
    .slice(1)
    .map((row) =>
      within(row)
        .getAllByRole("cell")
        .slice(0, 2)
        .map((cell) => cell.textContent),
    );
  expect(rows).toEqual([
    ["Version 4", "Being tested"],
    ["Version 3", "Current"],
    ["Version 2", "Rolled back"],
    ["Version 1", "Kept earlier"],
  ]);
  const page = within(screen.getByRole("main"));
  expect(page.queryByRole("textbox")).toBeNull();
  expect(page.queryByRole("button")).toBeNull();
});

it("shows what a version changed, with a sign on each line", async () => {
  open("/configuration/3", {
    "GET /api/configurations": versions,
    "GET /api/configurations/3/diff": diff,
  });
  expect(
    await screen.findByRole("heading", { name: "What changed from version 1" }),
  ).toBeDefined();
  expect(await screen.findByText("low to medium")).toBeDefined();
  expect(screen.getByText("openai/gpt-6-luna, no change")).toBeDefined();
  const lines = within(
    screen.getByRole("table", { name: "Changes to the instructions" }),
  )
    .getAllByRole("row")
    .map((row) =>
      within(row)
        .getAllByRole("cell")
        .map((cell) => cell.textContent)
        .join("|"),
    );
  expect(lines).toEqual([
    "|||Unchanged lines",
    "8|8||Decide.",
    "9||\u2212|Be quick.",
    "|9|+|Check the receipts.",
  ]);
});

it("says when a version changed only the model or the effort", async () => {
  open("/configuration/2", {
    "GET /api/configurations": versions,
    "GET /api/configurations/2/diff": { ...diff, lines: [] },
  });
  expect(await screen.findByText("The text is the same.")).toBeDefined();
});

it("shows no change for the first version, and says when there's no version", async () => {
  open("/configuration/1", { "GET /api/configurations": versions });
  expect(
    await screen.findByRole("heading", { name: "Version 1" }),
  ).toBeDefined();
  expect(screen.queryByRole("heading", { name: /What changed/ })).toBeNull();
  open("/configuration/9", { "GET /api/configurations": versions });
  expect(await screen.findByText("Version not found")).toBeDefined();
});

it("links a run to the version it used", async () => {
  open("/", {
    "GET /api/claims": [],
    "GET /api/dispatches/latest": { ...dispatch, version: 3 },
  });
  const link = await screen.findByRole("link", { name: "Version 3" });
  expect(link.getAttribute("href")).toBe("/configuration/3");
});
