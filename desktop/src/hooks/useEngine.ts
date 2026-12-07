import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import {
  getEngineStatus,
  getSystemInfo,
  onEngineStatus,
  type EngineReady,
  type EngineStatus,
} from "@/services/engine";

const ENGINE_STATUS_KEY = ["engine", "status"] as const;

/**
 * Current engine state. Seeded from the `get_engine_status` command and kept
 * live by the shell's `engine-status` events; also polls while starting in case
 * an event fired before the listener was attached.
 */
export function useEngineStatus() {
  const queryClient = useQueryClient();

  useEffect(() => {
    const unlisten = onEngineStatus((status) => queryClient.setQueryData(ENGINE_STATUS_KEY, status));
    return () => {
      void unlisten.then((fn) => fn());
    };
  }, [queryClient]);

  return useQuery<EngineStatus>({
    queryKey: ENGINE_STATUS_KEY,
    queryFn: getEngineStatus,
    refetchInterval: (query) => (query.state.data?.state === "starting" ? 1000 : false),
  });
}

/** The ready engine, or null while it is starting or has failed. */
export function useReadyEngine(): EngineReady | null {
  const { data } = useEngineStatus();
  return data?.state === "ready" ? data : null;
}

export function useSystemInfo(engine: EngineReady | null) {
  return useQuery({
    queryKey: ["engine", "system-info", engine?.pid],
    queryFn: () => getSystemInfo(engine!),
    enabled: engine !== null,
    staleTime: Infinity,
  });
}
