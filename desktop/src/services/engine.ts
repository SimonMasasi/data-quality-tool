/**
 * Access to the local engine sidecar.
 *
 * The Tauri shell starts the engine and reports its state through the
 * `get_engine_status` command and the `engine-status` event. Once the engine is
 * ready, the UI calls it directly over HTTP on 127.0.0.1 with the per-launch
 * bearer token the shell generated.
 */
import { invoke } from "@tauri-apps/api/core";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";

import type { components } from "@/api/generated/engine";

export type EngineReady = { state: "ready"; baseUrl: string; token: string; version: string; pid: number };
export type EngineStatus =
  | { state: "starting"; attempt: number }
  | EngineReady
  | { state: "failed"; message: string };

/** All engine API models, generated from its OpenAPI schema (scripts/gen-types.sh). */
export type Schemas = components["schemas"];
export type SystemInfo = Schemas["SystemInfo"];

export const ENGINE_STATUS_EVENT = "engine-status";

export function getEngineStatus(): Promise<EngineStatus> {
  return invoke<EngineStatus>("get_engine_status");
}

export function restartEngine(): Promise<void> {
  return invoke("restart_engine");
}

export function onEngineStatus(handler: (status: EngineStatus) => void): Promise<UnlistenFn> {
  return listen<EngineStatus>(ENGINE_STATUS_EVENT, (event) => handler(event.payload));
}

/** Engine error response: `detail` is user-facing; `code` is stable for branching (e.g. "signin_required"). */
export class EngineError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code?: string,
  ) {
    super(message);
  }
}

export function isEngineError(error: unknown, code?: string): error is EngineError {
  return error instanceof EngineError && (code === undefined || error.code === code);
}

/** Validation errors arrive as a list from FastAPI; flatten them to one readable line. */
function describeDetail(detail: unknown): string | undefined {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg ?? ""}`)
      .join("; ");
  }
  return undefined;
}

/** Call an engine endpoint; throws {@link EngineError} on non-2xx responses. */
export async function engineFetch<T>(engine: EngineReady, path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${engine.baseUrl}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${engine.token}`,
      "Content-Type": "application/json",
      ...init.headers,
    },
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { detail?: unknown; code?: string } | null;
    throw new EngineError(res.status, describeDetail(body?.detail) ?? res.statusText, body?.code);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function getSystemInfo(engine: EngineReady): Promise<SystemInfo> {
  return engineFetch<SystemInfo>(engine, "/api/system/info");
}
