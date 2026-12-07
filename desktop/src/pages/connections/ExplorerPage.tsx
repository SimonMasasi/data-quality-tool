import { useVirtualizer } from "@tanstack/react-virtual";
import { useSetAtom } from "jotai";
import { ChevronLeft, Eye, KeyRound, Search, Table2 } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { Link, useParams } from "react-router";

import { analysisSelectionAtom } from "@/atoms/selection";
import { Button } from "@/components/ui/Button";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/Feedback";
import { Input } from "@/components/ui/Field";
import { useConnection } from "@/hooks/useConnections";
import { useSchemas, useTableDetail, useTables } from "@/hooks/useMetadata";
import { cn } from "@/lib/cn";
import { formatRows } from "@/lib/format";
import { dialectLabel } from "@/services/connections";
import type { TableInfo } from "@/services/metadata";

export function ExplorerPage() {
  const { connectionId = "" } = useParams();
  const connection = useConnection(connectionId);
  const schemas = useSchemas(connectionId);
  const [picked, setSchema] = useState<string | null>(null);
  const [table, setTable] = useState<string | null>(null);

  // Until the user picks, show the account's default schema (or the first one).
  const schema = picked ?? schemas.data?.defaultSchema ?? schemas.data?.schemas[0] ?? null;

  return (
    <div className="flex h-full flex-col">
      <div className="mb-4">
        <Link to="/connections" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
          <ChevronLeft className="size-4" /> Connections
        </Link>
        <div className="mt-1 flex items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight">{connection.data?.name ?? "…"}</h1>
          {connection.data && <Badge tone="brand">{dialectLabel(connection.data.dialect)}</Badge>}
        </div>
      </div>

      {schemas.error ? (
        <Alert tone="error" title="Could not read the database catalog">
          {schemas.error.message}
        </Alert>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-[13rem_18rem_1fr] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <Pane title="Schemas">
            {schemas.isPending ? (
              <Spinner className="p-3" />
            ) : (
              <ul className="p-1.5">
                {schemas.data.schemas.map((s) => (
                  <li key={s}>
                    <button
                      type="button"
                      onClick={() => (setSchema(s), setTable(null))}
                      className={cn(
                        "w-full truncate rounded-md px-2.5 py-1.5 text-left text-sm",
                        s === schema ? "bg-brand-50 font-medium text-brand-700" : "hover:bg-slate-50",
                      )}
                    >
                      {s}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Pane>
          <TablesPane connectionId={connectionId} schema={schema} selected={table} onSelect={setTable} />
          <ColumnsPane connectionId={connectionId} schema={schema} table={table} />
        </div>
      )}
    </div>
  );
}

function Pane({ title, children, className }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={cn("flex min-h-0 flex-col border-r border-slate-200 last:border-r-0", className)}>
      <h2 className="border-b border-slate-200 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        {title}
      </h2>
      <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
    </section>
  );
}

function TablesPane({
  connectionId,
  schema,
  selected,
  onSelect,
}: {
  connectionId: string;
  schema: string | null;
  selected: string | null;
  onSelect: (t: string) => void;
}) {
  const tables = useTables(connectionId, schema);
  const [filter, setFilter] = useState("");
  const visible = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return (tables.data ?? []).filter((t) => !q || t.name.toLowerCase().includes(q));
  }, [tables.data, filter]);

  const scrollRef = useRef<HTMLDivElement>(null);
  // Schemas can hold thousands of tables: render only the rows on screen.
  // eslint-disable-next-line react-hooks/incompatible-library
  const virtual = useVirtualizer({
    count: visible.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => 36,
    overscan: 10,
  });

  return (
    <section className="flex min-h-0 flex-col border-r border-slate-200">
      <h2 className="border-b border-slate-200 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Tables {tables.data && <span className="font-normal normal-case">({tables.data.length})</span>}
      </h2>
      <div className="border-b border-slate-200 p-2">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-slate-400" />
          <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter tables" className="pl-8" />
        </div>
      </div>
      <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto">
        {tables.isPending && schema && <Spinner className="p-3" />}
        {tables.error && <Alert tone="error" className="m-2">{tables.error.message}</Alert>}
        {tables.data && visible.length === 0 && (
          <p className="p-3 text-sm text-slate-500">{filter ? "No tables match." : "No tables in this schema."}</p>
        )}
        <div style={{ height: virtual.getTotalSize(), position: "relative" }}>
          {virtual.getVirtualItems().map((row) => {
            const t = visible[row.index]!;
            return (
              <TableRow
                key={t.name}
                table={t}
                active={t.name === selected}
                onClick={() => onSelect(t.name)}
                style={{ position: "absolute", top: 0, left: 0, right: 0, transform: `translateY(${row.start}px)` }}
              />
            );
          })}
        </div>
      </div>
    </section>
  );
}

function TableRow({
  table,
  active,
  onClick,
  style,
}: {
  table: TableInfo;
  active: boolean;
  onClick: () => void;
  style: React.CSSProperties;
}) {
  const Icon = table.kind === "view" ? Eye : Table2;
  return (
    <button
      type="button"
      onClick={onClick}
      style={style}
      title={table.comment ?? undefined}
      className={cn(
        "flex h-9 items-center gap-2 px-3 text-left text-sm",
        active ? "bg-brand-50 font-medium text-brand-700" : "hover:bg-slate-50",
      )}
    >
      <Icon className="size-4 shrink-0 text-slate-400" />
      <span className="min-w-0 flex-1 truncate">{table.name}</span>
      <span className="shrink-0 text-xs text-slate-400">{formatRows(table.estimatedRows)}</span>
    </button>
  );
}

function ColumnsPane({ connectionId, schema, table }: { connectionId: string; schema: string | null; table: string | null }) {
  const detail = useTableDetail(connectionId, schema, table);
  const setSelection = useSetAtom(analysisSelectionAtom);
  // Selection is per table; reset it when the table changes.
  const [selection, setChecked] = useState<{ key: string; columns: Set<string> }>({ key: "", columns: new Set() });
  const key = `${schema}.${table}`;
  const checked = selection.key === key ? selection.columns : new Set<string>();

  if (!table) {
    return (
      <div className="p-6">
        <EmptyState icon={Table2} title="Pick a table">
          Choose a table to see its columns and select what to analyse.
        </EmptyState>
      </div>
    );
  }
  if (detail.isPending) return <Spinner className="p-4" label="Reading columns…" />;
  if (detail.error) return <Alert tone="error" className="m-4">{detail.error.message}</Alert>;

  const columns = detail.data.columns;
  const all = checked.size === columns.length;
  const toggle = (name: string) => {
    const next = new Set(checked);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    setChecked({ key, columns: next });
  };

  return (
    <section className="flex min-h-0 flex-col">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2">
        <h2 className="truncate text-sm font-semibold">
          {schema}.{table}
        </h2>
        <label className="flex items-center gap-2 text-xs text-slate-600">
          <input
            type="checkbox"
            checked={all}
            onChange={() => setChecked({ key, columns: all ? new Set() : new Set(columns.map((c) => c.name)) })}
          />
          Entire table
        </label>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-slate-50 text-left text-xs text-slate-500">
            <tr>
              <th className="w-8 px-4 py-2" />
              <th className="px-2 py-2 font-medium">Column</th>
              <th className="px-2 py-2 font-medium">Type</th>
              <th className="px-2 py-2 font-medium">Category</th>
              <th className="px-2 py-2 font-medium">Nullable</th>
            </tr>
          </thead>
          <tbody>
            {columns.map((c) => (
              <tr key={c.name} className="border-t border-slate-100 hover:bg-slate-50" onClick={() => toggle(c.name)}>
                <td className="px-4 py-2">
                  <input
                    type="checkbox"
                    aria-label={`Select ${c.name}`}
                    checked={checked.has(c.name)}
                    onChange={() => toggle(c.name)}
                    onClick={(e) => e.stopPropagation()}
                  />
                </td>
                <td className="px-2 py-2 font-medium" title={c.comment ?? undefined}>
                  <span className="inline-flex items-center gap-1.5">
                    {c.primaryKey && <KeyRound className="size-3.5 text-amber-500" aria-label="primary key" />}
                    {c.name}
                  </span>
                </td>
                <td className="px-2 py-2 font-mono text-xs text-slate-600">{c.nativeType}</td>
                <td className="px-2 py-2 text-slate-600">{c.category}</td>
                <td className="px-2 py-2 text-slate-600">{c.nullable ? "yes" : "no"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between border-t border-slate-200 px-4 py-2.5">
        <p className="text-sm text-slate-600">
          {checked.size} of {columns.length} columns selected
        </p>
        <Button
          disabled={checked.size === 0}
          onClick={() => {
            setSelection({ connectionId, schema: schema!, table, columns: [...checked] });
            toast.success("Selection saved. Running analyses arrives in the next phase.");
          }}
        >
          Use for analysis
        </Button>
      </div>
    </section>
  );
}
