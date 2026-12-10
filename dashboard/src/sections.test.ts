import { expect, it } from "vitest";
import { sectionRead } from "./sections";

it("reads a section's heading and text", () => {
  expect(sectionRead("Wording section 10: Payment\n\nThe order.")).toEqual({
    heading: "Wording section 10: Payment",
    document: "Wording",
    number: 10,
    text: "The order.",
  });
});

it("keeps a heading it doesn't recognize", () => {
  expect(sectionRead("Something else")).toEqual({
    heading: "Something else",
    document: "",
    number: 0,
    text: "",
  });
});
