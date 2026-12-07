import { Database, FolderTree, Pencil, Plug, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { useState } from "react";
import toast from "react-hot-toast";
import { Link } from "react-router";

import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/Feedback";
import { useConnections, useDeleteConnection, useTestSavedConnection } from "@/hooks/useConnections";
import { fromNow } from "@/lib/format";
import { dialectLabel, type Connection } from "@/services/connections";

import { ConnectionFormDialog } from "./ConnectionFormDialog";
import { TestResult } from "./TestResult";

export function ConnectionsPage() {
  const connections = useConnections();
  const [editing, setEditing] = useState<Connection | "new" | null>(null);
  const [deleting, setDeleting] = useState<Connection | null>(null);

  return (
    <div className="max-w-5xl">
      <div className="flex items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Connections</h1>
          <p className="mt-1 text-sm text-slate-600">Databases you can analyse. Only you can see your connections.</p>
        </div>
        <Button onClick={() => setEditing("new")}>
          <Plus className="size-4" /> New connection
        </Button>
      </div>

      <div className="mt-6">
        {connections.isPending && <Spinner label="Loading connections…" />}
        {connections.error && <Alert tone="error">{connections.error.message}</Alert>}
        {connections.data?.length === 0 && (
          <EmptyState
            icon={Database}
            title="No connections yet"
            action={
              <Button onClick={() => setEditing("new")}>
                <Plus className="size-4" /> New connection
              </Button>
            }
          >
            Add an Oracle, PostgreSQL or MySQL database. Passwords are kept in your system keychain.
          </EmptyState>
        )}
        {connections.data && connections.data.length > 0 && (
          <ul className="space-y-3">
            {connections.data.map((c) => (
              <ConnectionRow key={c.id} connection={c} onEdit={() => setEditing(c)} onDelete={() => setDeleting(c)} />
            ))}
          </ul>
        )}
      </div>

      {editing && (
        <ConnectionFormDialog
          open
          connection={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
      {deleting && <DeleteDialog connection={deleting} onClose={() => setDeleting(null)} />}
    </div>
  );
}

function ConnectionRow({
  connection: c,
  onEdit,
  onDelete,
}: {
  connection: Connection;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const test = useTestSavedConnection();
  return (
    <li className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-medium">{c.name}</p>
            <Badge tone="brand">{dialectLabel(c.dialect)}</Badge>
            {c.lastTestOk === true && <Badge tone="success">Reachable</Badge>}
            {c.lastTestOk === false && <Badge tone="danger">Last test failed</Badge>}
            {c.writeAccess === "detected" && (
              <Badge tone="warning">
                <ShieldAlert className="size-3" /> Account can write
              </Badge>
            )}
          </div>
          <p className="mt-1 truncate text-sm text-slate-500">
            {c.username}@{c.host}:{c.port}/{c.database} · tested {fromNow(c.lastTestedAt)}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <Link
            to={`/connections/${c.id}`}
            className="inline-flex items-center gap-1.5 rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700"
          >
            <FolderTree className="size-4" /> Browse
          </Link>
          <Button variant="secondary" size="sm" onClick={() => test.mutate(c.id)} loading={test.isPending}>
            {!test.isPending && <Plug className="size-3.5" />} Test
          </Button>
          <Button variant="ghost" size="sm" aria-label={`Edit ${c.name}`} onClick={onEdit}>
            <Pencil className="size-4" />
          </Button>
          <Button variant="ghost" size="sm" aria-label={`Delete ${c.name}`} onClick={onDelete}>
            <Trash2 className="size-4" />
          </Button>
        </div>
      </div>
      {test.data && <TestResult result={test.data} className="mt-3" />}
      {test.error && <TestResult error={test.error.message} className="mt-3" />}
    </li>
  );
}

function DeleteDialog({ connection, onClose }: { connection: Connection; onClose: () => void }) {
  const remove = useDeleteConnection();
  return (
    <Dialog
      open
      title="Delete connection?"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="danger"
            loading={remove.isPending}
            onClick={() =>
              remove.mutate(connection.id, {
                onSuccess: () => (toast.success("Connection deleted"), onClose()),
              })
            }
          >
            Delete
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        <span className="font-medium text-slate-900">{connection.name}</span> and its saved password will be removed
        from this device. The database itself is not affected.
      </p>
      {remove.error && <Alert tone="error" className="mt-3">{remove.error.message}</Alert>}
    </Dialog>
  );
}
