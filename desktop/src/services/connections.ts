import { engineFetch, type EngineReady, type Schemas } from "@/services/engine";

export type Connection = Schemas["ConnectionOut"];
export type ConnectionCreate = Schemas["ConnectionCreate"];
export type ConnectionUpdate = Schemas["ConnectionUpdate"];
export type ConnectionTestRequest = Schemas["ConnectionTestRequest"];
export type ConnectionTestResult = Schemas["ConnectionTestResult"];
export type Dialect = Connection["dialect"];

export const DIALECTS: { value: Dialect; label: string; defaultPort: number; databaseLabel: string }[] = [
  { value: "oracle", label: "Oracle", defaultPort: 1521, databaseLabel: "Service name" },
  { value: "postgresql", label: "PostgreSQL", defaultPort: 5432, databaseLabel: "Database" },
  { value: "mysql", label: "MySQL", defaultPort: 3306, databaseLabel: "Database" },
];

export const dialectLabel = (d: Dialect) => DIALECTS.find((x) => x.value === d)?.label ?? d;

export const listConnections = (e: EngineReady) => engineFetch<Connection[]>(e, "/api/connections");

export const getConnection = (e: EngineReady, id: string) =>
  engineFetch<Connection>(e, `/api/connections/${encodeURIComponent(id)}`);

export const createConnection = (e: EngineReady, body: ConnectionCreate) =>
  engineFetch<Connection>(e, "/api/connections", { method: "POST", body: JSON.stringify(body) });

export const updateConnection = (e: EngineReady, id: string, body: ConnectionUpdate) =>
  engineFetch<Connection>(e, `/api/connections/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(body),
  });

export const deleteConnection = (e: EngineReady, id: string) =>
  engineFetch<void>(e, `/api/connections/${encodeURIComponent(id)}`, { method: "DELETE" });

export const testConnectionParams = (e: EngineReady, body: ConnectionTestRequest) =>
  engineFetch<ConnectionTestResult>(e, "/api/connections/test", { method: "POST", body: JSON.stringify(body) });

export const testSavedConnection = (e: EngineReady, id: string) =>
  engineFetch<ConnectionTestResult>(e, `/api/connections/${encodeURIComponent(id)}/test`, { method: "POST" });
