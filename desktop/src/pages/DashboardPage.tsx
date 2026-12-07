import { ArrowRight, Database } from "lucide-react";
import { Link } from "react-router";

import { EngineStatusCard } from "@/components/EngineStatusCard";
import { useSession } from "@/hooks/useAuth";
import { useConnections } from "@/hooks/useConnections";

export function DashboardPage() {
  const session = useSession();
  const connections = useConnections();
  const count = connections.data?.length ?? 0;

  return (
    <div className="max-w-4xl">
      <h1 className="text-2xl font-semibold tracking-tight">Welcome, {session.user.fullName.split(" ")[0]}</h1>
      <p className="mt-1 text-sm text-fg-muted">
        Connect a database, pick the tables and columns to check, and run an analysis.
      </p>

      <Link
        to="/connections"
        className="mt-6 flex items-center justify-between rounded-xl border border-line bg-surface p-5 shadow-sm hover:border-brand-500"
      >
        <div className="flex items-center gap-3">
          <Database className="size-5 text-brand-600 dark:text-brand-300" />
          <div>
            <p className="font-medium">Connections</p>
            <p className="text-sm text-fg-subtle">
              {connections.isPending
                ? "Loading…"
                : count === 0
                  ? "Add your first Oracle, PostgreSQL or MySQL connection"
                  : `${count} saved connection${count === 1 ? "" : "s"}`}
            </p>
          </div>
        </div>
        <ArrowRight className="size-4 text-fg-faint" />
      </Link>

      <h2 className="mt-8 text-sm font-semibold uppercase tracking-wide text-fg-subtle">System</h2>
      <div className="mt-2">
        <EngineStatusCard />
      </div>
    </div>
  );
}
