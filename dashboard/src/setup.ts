import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import { signInAs } from "./testing";

// Every test starts with Dana Whitfield signed in, as every page needs a handler.
// jsdom has no way to open or close a <dialog>, so these stand in for the browser's.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
  this.dispatchEvent(new Event("close"));
};

beforeEach(() => signInAs("dana.whitfield@undercover.example"));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
  delete document.documentElement.dataset.theme;
});
