import { createContext, useContext } from "react";

import type { EngineReady } from "@/services/engine";

/** The ready engine. Provided by <EngineGate>, so everything below it can assume the engine is up. */
export const EngineContext = createContext<EngineReady | null>(null);

export function useEngine(): EngineReady {
  const engine = useContext(EngineContext);
  if (!engine) throw new Error("useEngine() must be used inside <EngineGate>");
  return engine;
}

/** Query-key prefix scoped to this engine process, so a restarted engine never serves stale cache. */
export function useEngineKey(): readonly [string, number] {
  return ["engine", useEngine().pid] as const;
}
