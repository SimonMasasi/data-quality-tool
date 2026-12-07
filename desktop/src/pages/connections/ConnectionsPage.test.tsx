import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Connection } from "@/services/connections";
import { renderWithEngine } from "@/test/render";

import { ConnectionsPage } from "./ConnectionsPage";

const svc = vi.hoisted(() => ({ list: vi.fn(), test: vi.fn() }));
vi.mock("@/services/connections", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/connections")>()),
  listConnections: svc.list,
  testSavedConnection: svc.test,
}));

const ORACLE: Connection = {
  id: "c1",
  name: "Core banking",
  dialect: "oracle",
  host: "db.internal",
  port: 1521,
  database: "ORCLPDB1",
  username: "dq_reader",
  options: {},
  createdAt: "2026-11-28T10:00:00Z",
  updatedAt: "2026-11-28T10:00:00Z",
  lastTestedAt: null,
  lastTestOk: null,
  writeAccess: null,
};

describe("ConnectionsPage", () => {
  it("shows an empty state", async () => {
    svc.list.mockResolvedValue([]);
    renderWithEngine(<ConnectionsPage />);
    expect(await screen.findByText("No connections yet")).toBeInTheDocument();
  });

  it("lists connections and warns when a test finds write access", async () => {
    svc.list.mockResolvedValue([ORACLE]);
    svc.test.mockResolvedValue({ ok: true, latencyMs: 12, serverVersion: "23.5", writeAccess: "detected" });
    renderWithEngine(<ConnectionsPage />);
    expect(await screen.findByText("Core banking")).toBeInTheDocument();
    expect(screen.getByText("dq_reader@db.internal:1521/ORCLPDB1 · tested never")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /test/i }));
    expect(await screen.findByText("Connected")).toBeInTheDocument();
    expect(screen.getByText("This account can modify data")).toBeInTheDocument();
  });

  it("opens the new-connection form with Oracle defaults", async () => {
    svc.list.mockResolvedValue([]);
    renderWithEngine(<ConnectionsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: /new connection/i }))[0]!);
    expect(screen.getByRole("dialog", { name: "New connection" })).toBeInTheDocument();
    expect(screen.getByLabelText("Port")).toHaveValue("1521");
    expect(screen.getByLabelText("Service name")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Database type"), "postgresql");
    expect(screen.getByLabelText("Port")).toHaveValue("5432");
    expect(screen.getByLabelText("Database")).toBeInTheDocument();
  });
});
