import { useQuery } from "@tanstack/react-query";

import { useEngine, useEngineKey } from "@/hooks/engineContext";
import { describeTable, listSchemas, listTables } from "@/services/metadata";

// Catalog data changes rarely; keep it for the session and let the user refresh explicitly.
const STALE = 5 * 60_000;

export function useSchemas(connectionId: string) {
  const engine = useEngine();
  return useQuery({
    queryKey: [...useEngineKey(), "metadata", connectionId, "schemas"],
    queryFn: () => listSchemas(engine, connectionId),
    staleTime: STALE,
  });
}

export function useTables(connectionId: string, schema: string | null) {
  const engine = useEngine();
  return useQuery({
    queryKey: [...useEngineKey(), "metadata", connectionId, "tables", schema],
    queryFn: () => listTables(engine, connectionId, schema!),
    enabled: schema !== null,
    staleTime: STALE,
  });
}

export function useTableDetail(connectionId: string, schema: string | null, table: string | null) {
  const engine = useEngine();
  return useQuery({
    queryKey: [...useEngineKey(), "metadata", connectionId, "table", schema, table],
    queryFn: () => describeTable(engine, connectionId, schema!, table!),
    enabled: schema !== null && table !== null,
    staleTime: STALE,
  });
}
