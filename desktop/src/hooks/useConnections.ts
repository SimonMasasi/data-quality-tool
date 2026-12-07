import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useEngine, useEngineKey } from "@/hooks/engineContext";
import {
  createConnection,
  deleteConnection,
  getConnection,
  listConnections,
  testConnectionParams,
  testSavedConnection,
  updateConnection,
  type ConnectionCreate,
  type ConnectionTestRequest,
  type ConnectionUpdate,
} from "@/services/connections";

function useConnectionsKey() {
  return [...useEngineKey(), "connections"] as const;
}

export function useConnections() {
  const engine = useEngine();
  return useQuery({ queryKey: useConnectionsKey(), queryFn: () => listConnections(engine) });
}

export function useConnection(id: string) {
  const engine = useEngine();
  return useQuery({ queryKey: [...useConnectionsKey(), id], queryFn: () => getConnection(engine, id) });
}

function useInvalidateConnections() {
  const queryClient = useQueryClient();
  const key = useConnectionsKey();
  return () => queryClient.invalidateQueries({ queryKey: key });
}

export function useCreateConnection() {
  const engine = useEngine();
  const invalidate = useInvalidateConnections();
  return useMutation({ mutationFn: (body: ConnectionCreate) => createConnection(engine, body), onSuccess: invalidate });
}

export function useUpdateConnection() {
  const engine = useEngine();
  const queryClient = useQueryClient();
  const invalidate = useInvalidateConnections();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: ConnectionUpdate }) => updateConnection(engine, id, body),
    onSuccess: async (_, { id }) => {
      // Credentials or host may have changed: cached metadata is no longer trustworthy.
      queryClient.removeQueries({ queryKey: ["engine", engine.pid, "metadata", id] });
      await invalidate();
    },
  });
}

export function useDeleteConnection() {
  const engine = useEngine();
  const invalidate = useInvalidateConnections();
  return useMutation({ mutationFn: (id: string) => deleteConnection(engine, id), onSuccess: invalidate });
}

export function useTestConnectionParams() {
  const engine = useEngine();
  return useMutation({ mutationFn: (body: ConnectionTestRequest) => testConnectionParams(engine, body) });
}

export function useTestSavedConnection() {
  const engine = useEngine();
  const invalidate = useInvalidateConnections();
  return useMutation({ mutationFn: (id: string) => testSavedConnection(engine, id), onSuccess: invalidate });
}
