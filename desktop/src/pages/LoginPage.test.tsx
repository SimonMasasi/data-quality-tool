import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AuthState } from "@/services/auth";
import { renderWithEngine, TEST_ENGINE } from "@/test/render";

import { LoginPage } from "./LoginPage";

/** Answer every engine call with the given status and JSON body (exercises engineFetch's error parsing). */
function engineResponds(status: number, body: unknown) {
  const fetchMock = vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

const STATE: AuthState = {
  serverUrl: "http://127.0.0.1:8000",
  deviceId: "11111111-2222-3333-4444-555555555555",
  session: null,
  notice: null,
  knownUsers: [{ email: "ana@bank.test", fullName: "Ana Lyst", institutionName: "Test Bank", offlineAvailable: true }],
};

describe("LoginPage", () => {
  it("prefills the last account and marks it offline-ready", () => {
    renderWithEngine(<LoginPage state={STATE} />);
    expect(screen.getByLabelText("Email")).toHaveValue("ana@bank.test");
    expect(screen.getByText("Offline ready")).toBeInTheDocument();
  });

  it("explains that the first sign-in needs the network", async () => {
    const fetchMock = engineResponds(503, { detail: "Can't reach the server.", code: "offline_first_signin" });
    renderWithEngine(<LoginPage state={{ ...STATE, knownUsers: [] }} />);
    await userEvent.type(screen.getByLabelText("Email"), "new@bank.test");
    await userEvent.type(screen.getByLabelText("Password"), "pw");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("No connection to the server")).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(`${TEST_ENGINE.baseUrl}/api/auth/login`);
    expect(JSON.parse(init.body as string)).toEqual({ email: "new@bank.test", password: "pw" });
    expect(new Headers(init.headers).get("Authorization")).toBe(`Bearer ${TEST_ENGINE.token}`);
  });

  it("shows wrong-password errors and clears the password", async () => {
    engineResponds(401, { detail: "Invalid email or password", code: "invalid_credentials" });
    renderWithEngine(<LoginPage state={STATE} />);
    await userEvent.type(screen.getByLabelText("Password"), "nope");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Invalid email or password")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveValue("");
  });

  it("shows why the previous session ended", () => {
    renderWithEngine(<LoginPage state={{ ...STATE, notice: "Your account has been disabled" }} />);
    expect(screen.getByText("Your account has been disabled")).toBeInTheDocument();
  });
});
