import type { Step } from "./api";

// A read step starts with a heading such as "Manual section 9: Repeat claims",
// then a blank line and the section's text.
const HEADING = /^(Wording|Manual) section (\d+): (.+)$/;

export interface SectionRead {
  heading: string;
  document: string;
  number: number;
  text: string;
}

export function sectionRead(content: string): SectionRead {
  const [heading, ...rest] = content.split("\n");
  const match = HEADING.exec(heading);
  return {
    heading,
    document: match?.[1] ?? "",
    number: Number(match?.[2] ?? 0),
    text: rest.join("\n").trim(),
  };
}

// The sections read, each once: the wording's first, then the manual's, in
// section order.
export function sectionsRead(steps: Step[]): SectionRead[] {
  const sections = new Map<string, SectionRead>();
  for (const step of steps) {
    if (step.kind !== "read") continue;
    const section = sectionRead(step.content);
    sections.set(section.heading, section);
  }
  return [...sections.values()].sort(
    (a, b) =>
      Number(a.document === "Manual") - Number(b.document === "Manual") ||
      a.number - b.number,
  );
}
