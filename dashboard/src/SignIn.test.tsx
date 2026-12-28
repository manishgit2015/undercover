import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { api } from "./api";
import { signOut } from "./auth";
import { Refusal, type Routes, stubApi, summary } from "./testing";

const SIGN_IN = "POST http://auth.test/auth/v1/token?grant_type=password";
const queue = { "GET /api/claims": [summary] };

function open(routes: Routes) {
  const fetchMock = stubApi(routes);
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  );
  return fetchMock;
}

async function enter(password: string) {
  const email = await screen.findByLabelText("Email address");
  fireEvent.change(email, {
    target: { value: "dana.whitfield@undercover.example" },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: password },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

it("shows no page until a handler signs in", async () => {
  await signOut();
  const fetchMock = open(queue);
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeDefined();
  expect(screen.queryByRole("navigation")).toBeNull();
  expect(
    fetchMock.mock.calls.filter(([path]) => path.startsWith("/api")),
  ).toEqual([]);

  await enter("test-password");
  expect(await screen.findByRole("link", { name: "CLM-1002" })).toBeDefined();
  expect(screen.getByText("Dana Whitfield")).toBeDefined();
});

it("signs out", async () => {
  open(queue);
  fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeDefined();
  expect(screen.queryByRole("link", { name: "CLM-1002" })).toBeNull();
});

it("says when the password is wrong", async () => {
  await signOut();
  const routes: Routes = {
    [SIGN_IN]: Response.json(
      { error_code: "invalid_credentials", msg: "Invalid login credentials" },
      { status: 400 },
    ),
  };
  open(routes);
  await enter("wrong");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "That email address or password isn't right.",
  );
  expect(screen.getByRole("button", { name: "Sign in" })).toHaveProperty(
    "disabled",
    false,
  );

  routes[SIGN_IN] = Response.json({ msg: "Down" }, { status: 500 });
  await enter("test-password");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The sign-in service can't be reached. Try again in a minute.",
  );
});

it("goes back to the sign-in page when the sign-in has ended", async () => {
  open({
    ...queue,
    "POST /api/dispatches/start": new Refusal(401, "Sign in to do this."),
  });
  await screen.findByRole("link", { name: "CLM-1002" });
  await expect(api.startDispatch(3)).rejects.toThrow("Sign in to do this.");
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeDefined();
  expect(screen.getByRole("alert").textContent).toContain(
    "Your sign-in isn't valid any more.",
  );

  await enter("test-password");
  fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeDefined();
  expect(screen.queryByRole("alert")).toBeNull();
});

it.each(["", "not an address"])(
  "says when sign-in isn't set up, with the address %j",
  async (address) => {
    vi.stubEnv("VITE_SUPABASE_URL", address);
    vi.resetModules();
    const fresh = await import("./App");
    render(
      <MemoryRouter>
        <fresh.App />
      </MemoryRouter>,
    );
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Sign-in isn't set up.",
    );
    await enter("test-password");
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Sign-in isn't set up.",
    );
  },
);

it("says when a sign-in isn't a handler's, with a way out", async () => {
  open({
    "GET /api/signed-in-handler": new Refusal(403, "Not one of our handlers."),
  });
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Not one of our handlers.",
  );
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeDefined();
});
