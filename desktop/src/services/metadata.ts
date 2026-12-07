import { engineFetch, type EngineReady, type Schemas } from "@/services/engine";

export type SchemaList = Schemas["SchemaList"];
export type TableInfo = Schemas["TableInfo"];
export type TableDetail = Schemas["TableDetail"];
export type ColumnInfo = Schemas["ColumnInfo"];

const base = (id: string) => `/api/connections/${encodeURIComponent(id)}`;

export const listSchemas = (e: EngineReady, connectionId: string) =>
  engineFetch<SchemaList>(e, `${base(connectionId)}/schemas`);

export const listTables = (e: EngineReady, connectionId: string, schema: string) =>
  engineFetch<TableInfo[]>(e, `${base(connectionId)}/tables?${new URLSearchParams({ schema })}`);

export const describeTable = (e: EngineReady, connectionId: string, schema: string, name: string) =>
  engineFetch<TableDetail>(e, `${base(connectionId)}/table?${new URLSearchParams({ schema, name })}`);
