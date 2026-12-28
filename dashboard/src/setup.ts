import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import { signInAs } from "./testing";

// Every test starts with Dana Whitfield signed in, as every page needs a handler.
beforeEach(() => signInAs("dana.whitfield@undercover.example"));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
});
