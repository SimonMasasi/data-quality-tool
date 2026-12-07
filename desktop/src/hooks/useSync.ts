import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useEngine, useEngineKey } from "@/hooks/engineContext";
import { getSyncStatus, syncNow } from "@/services/sync";

export function useSyncStatus() {
  const engine = useEngine();
  return useQuery({
    queryKey: [...useEngineKey(), "sync"],
    queryFn: () => getSyncStatus(engine),
    refetchInterval: 15_000,
  });
}

export function useSyncNow() {
  const engine = useEngine();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => syncNow(engine),
    onSuccess: (status) => {
      queryClient.setQueryData(["engine", engine.pid, "sync"], status);
      return queryClient.invalidateQueries({ queryKey: ["engine", engine.pid, "auth"] });
    },
  });
}
