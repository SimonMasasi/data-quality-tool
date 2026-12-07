import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { EngineStatus, SystemInfo } from "@/services/engine";

import { EngineStatusCard } from "./EngineStatusCard";

const engine = vi.hoisted(() => ({
  status: null as EngineStatus | null,
  info: null as SystemInfo | null,
}));

vi.mock("@/services/engine", () => ({
  getEngineStatus: () => Promise.resolve(engine.status),
  getSystemInfo: () => Promise.resolve(engine.info),
  onEngineStatus: () => Promise.resolve(() => {}),
  restartEngine: () => Promise.resolve(),
}));

function renderCard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <EngineStatusCard />
    </QueryClientProvider>,
  );
}

describe("EngineStatusCard", () => {
  beforeEach(() => {
    engine.status = null;
    engine.info = null;
  });

  it("shows the starting state", async () => {
    engine.status = { state: "starting", attempt: 1 };
    renderCard();
    expect(await screen.findByText("Starting analysis engine…")).toBeInTheDocument();
  });

  it("shows connected with library checks once ready", async () => {
    engine.status = { state: "ready", baseUrl: "http://127.0.0.1:1", token: "t", version: "0.1.0", pid: 42 };
    engine.info = {
      engineVersion: "0.1.0",
      pythonVersion: "3.13",
      platform: "test",
      dataDir: "/tmp",
      libraries: [{ name: "duckdb", ok: true, version: "2.0.1" }],
    };
    renderCard();
    expect(await screen.findByText("Engine connected")).toBeInTheDocument();
    expect(await screen.findByText("duckdb")).toBeInTheDocument();
  });

  it("offers a restart when the engine failed", async () => {
    engine.status = { state: "failed", message: "engine exited with code 1" };
    renderCard();
    expect(await screen.findByText("Analysis engine stopped")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /restart engine/i })).toBeInTheDocument();
  });
});
