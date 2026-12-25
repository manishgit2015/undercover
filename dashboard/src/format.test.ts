import { expect, it } from "vitest";
import {
  addOnName,
  date,
  dateTime,
  failures,
  label,
  money,
  runLabels,
  todoLabels,
} from "./format";

it("formats money in US dollars", () => {
  expect(money(1150)).toBe("$1,150.00");
  expect(money(0)).toBe("$0.00");
});

it("formats dates without shifting the day", () => {
  expect(date("2026-06-24")).toBe("Jun 24, 2026");
});

it("turns codes into labels", () => {
  expect(label("trip_delay")).toBe("Trip delay");
  expect(addOnName("electronics_plus")).toBe("Electronics Plus");
  expect(addOnName("new_add_on")).toBe("New add on");
});

it("formats a moment with its date and time", () => {
  expect(dateTime("2026-12-10T12:00:00+00:00")).toMatch(
    /^Dec 10, 2026, \d{1,2}:\d{2}:00 [AP]M$/,
  );
});

it("says how often a claim failed", () => {
  expect(failures(1, "No decision")).toBe(
    "Failed once. Last reason: No decision",
  );
  expect(failures(2, null)).toBe("Failed twice");
  expect(failures(3, "Timed out")).toBe(
    "Failed 3 times. Last reason: Timed out",
  );
});

it("labels to-do items and runs", () => {
  expect(todoLabels.to_do).toBe("To do");
  expect(runLabels.stopped).toBe("Stopped");
});
