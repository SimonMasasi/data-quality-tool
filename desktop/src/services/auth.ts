import { engineFetch, type EngineReady, type Schemas } from "@/services/engine";

export type AuthState = Schemas["AuthState"];
export type SessionInfo = Schemas["SessionInfo"];
export type SessionUser = Schemas["SessionUser"];

export const getAuthState = (e: EngineReady) => engineFetch<AuthState>(e, "/api/auth/state");

export const login = (e: EngineReady, email: string, password: string) =>
  engineFetch<SessionInfo>(e, "/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });

export const logout = (e: EngineReady) => engineFetch<void>(e, "/api/auth/logout", { method: "POST" });

export const setServerUrl = (e: EngineReady, serverUrl: string) =>
  engineFetch<AuthState>(e, "/api/auth/server", { method: "PUT", body: JSON.stringify({ serverUrl }) });
