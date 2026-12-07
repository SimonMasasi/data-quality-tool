import type { ReactNode } from "react";

import { EngineStatusCard } from "@/components/EngineStatusCard";
import { EngineContext } from "@/hooks/engineContext";
import { useReadyEngine } from "@/hooks/useEngine";

/** Renders children only once the engine sidecar is up, and provides it to them. */
export function EngineGate({ children }: { children: ReactNode }) {
  const engine = useReadyEngine();
  if (!engine) {
    return (
      <div className="flex h-full items-center justify-center p-8">
        <div className="w-full max-w-lg">
          <EngineStatusCard />
        </div>
      </div>
    );
  }
  return <EngineContext.Provider value={engine}>{children}</EngineContext.Provider>;
}
