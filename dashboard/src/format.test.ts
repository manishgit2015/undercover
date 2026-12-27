import { expect, it } from "vitest";
import {
  addOnName,
  cost,
  date,
  dateTime,
  duration,
  failures,
  label,
  money,
  runLabels,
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

it("formats a model's cost to a hundredth of a cent", () => {
  expect(cost(0.0041234)).toBe("$0.0041");
  expect(cost(1.5)).toBe("$1.5000");
  expect(cost(null)).toBe("Not reported");
});

it("formats a length of time", () => {
  expect(duration(46.4)).toBe("46 s");
  expect(duration(59.6)).toBe("1 min 0 s");
  expect(duration(754)).toBe("12 min 34 s");
  expect(duration(null)).toBe("Not recorded");
});

it("labels runs", () => {
  expect(runLabels.stopped).toBe("Stopped");
});
