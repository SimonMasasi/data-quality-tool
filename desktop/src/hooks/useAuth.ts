import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useEngine, useEngineKey } from "@/hooks/engineContext";
import { getAuthState, login, logout, setServerUrl, type SessionInfo } from "@/services/auth";

export const AUTH_KEY = "auth";

export function useAuthState() {
  const engine = useEngine();
  return useQuery({ queryKey: [...useEngineKey(), AUTH_KEY], queryFn: () => getAuthState(engine) });
}

/** The signed-in session. Only call below <AuthGate>, which guarantees there is one. */
export function useSession(): SessionInfo {
  const session = useAuthState().data?.session;
  if (!session) throw new Error("useSession() must be used inside <AuthGate>");
  return session;
}

export function useLogin() {
  const engine = useEngine();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) => login(engine, email, password),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["engine", engine.pid] }),
  });
}

export function useLogout() {
  const engine = useEngine();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => logout(engine),
    onSuccess: () => {
      // Drop everything cached for the previous user, then re-read auth state.
      queryClient.removeQueries({ queryKey: ["engine", engine.pid], predicate: (q) => q.queryKey[2] !== AUTH_KEY });
      return queryClient.invalidateQueries({ queryKey: ["engine", engine.pid, AUTH_KEY] });
    },
  });
}

export function useSetServerUrl() {
  const engine = useEngine();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (url: string) => setServerUrl(engine, url),
    onSuccess: (state) => queryClient.setQueryData(["engine", engine.pid, AUTH_KEY], state),
  });
}
