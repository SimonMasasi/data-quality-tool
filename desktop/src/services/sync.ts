import { engineFetch, type EngineReady, type Schemas } from "@/services/engine";

export type SyncStatus = Schemas["SyncStatus"];

export const getSyncStatus = (e: EngineReady) => engineFetch<SyncStatus>(e, "/api/sync/status");

export const syncNow = (e: EngineReady) => engineFetch<SyncStatus>(e, "/api/sync/run", { method: "POST" });
