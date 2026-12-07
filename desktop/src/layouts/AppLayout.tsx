import {
  BarChart3,
  CloudOff,
  Database,
  FileText,
  LayoutDashboard,
  LogOut,
  RefreshCw,
  Settings,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import { NavLink, Outlet } from "react-router";

import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/Button";
import { Alert, Badge } from "@/components/ui/Feedback";
import { useLogout, useSession } from "@/hooks/useAuth";
import { useSyncNow, useSyncStatus } from "@/hooks/useSync";
import { cn } from "@/lib/cn";
import { formatDateTime, fromNow } from "@/lib/format";

const NAV: { label: string; to?: string; icon: LucideIcon }[] = [
  { label: "Dashboard", to: "/", icon: LayoutDashboard },
  { label: "Connections", to: "/connections", icon: Database },
  // Arrive in later phases.
  { label: "Analyses", icon: BarChart3 },
  { label: "Recommendations", icon: ShieldCheck },
  { label: "Reports", icon: FileText },
  { label: "Settings", icon: Settings },
];

const ROLE_LABEL = { admin: "Admin", approver: "Approver", analyst: "Analyst" } as const;

export function AppLayout() {
  const session = useSession();
  return (
    <div className="flex h-full">
      <aside className="flex w-60 shrink-0 flex-col border-r border-line bg-surface">
        <div className="px-5 py-5">
          <p className="text-sm font-semibold tracking-tight text-accent">Data Quality Tool</p>
          <p className="mt-0.5 truncate text-xs text-fg-subtle">{session.user.institutionName}</p>
        </div>
        <nav className="flex flex-col gap-0.5 px-3">
          {NAV.map(({ label, to, icon: Icon }) =>
            to ? (
              <NavLink
                key={label}
                to={to}
                end={to === "/"}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm",
                    isActive ? "bg-accent-soft font-medium text-accent" : "text-fg-muted hover:bg-subtle",
                  )
                }
              >
                <Icon className="size-4" />
                {label}
              </NavLink>
            ) : (
              <span
                key={label}
                aria-disabled
                title="Coming in a later phase"
                className="flex items-center gap-2.5 rounded-md px-3 py-2 text-sm text-fg-faint"
              >
                <Icon className="size-4" />
                {label}
              </span>
            ),
          )}
        </nav>
        <div className="mt-auto space-y-3 border-t border-line p-3">
          <div className="flex items-center justify-between px-1">
            <span className="text-xs text-fg-subtle">Theme</span>
            <ThemeToggle />
          </div>
          <SyncIndicator />
          <UserCard />
        </div>
      </aside>
      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <SessionBanner />
        <div className="flex-1 overflow-y-auto p-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

function SessionBanner() {
  const session = useSession();
  if (session.mode === "offline") {
    return (
      <Alert tone="warning" className="rounded-none border-x-0 border-t-0">
        Working offline. Offline access lasts until {formatDateTime(session.leaseExpiresAt)}. Activity is kept on this
        device and syncs when the server is reachable.
      </Alert>
    );
  }
  if (!session.canSync) {
    return (
      <Alert tone="warning" className="rounded-none border-x-0 border-t-0">
        Your server session has expired. Sign out and sign in again to resume syncing.
      </Alert>
    );
  }
  return null;
}

function SyncIndicator() {
  const { data } = useSyncStatus();
  const syncNow = useSyncNow();
  if (!data) return null;
  const offline = data.serverReachable === false;
  return (
    <div className="flex items-center justify-between gap-2 rounded-md bg-subtle px-2.5 py-2 text-xs">
      <div className="min-w-0">
        <p className="flex items-center gap-1.5 font-medium text-fg-secondary">
          {offline && <CloudOff className="size-3.5 text-amber-600 dark:text-amber-400" />}
          {data.pending === 0 ? "All activity synced" : `${data.pending} event${data.pending === 1 ? "" : "s"} to sync`}
        </p>
        <p className="truncate text-fg-subtle" title={data.lastError ?? undefined}>
          {data.lastError ? data.lastError : `Last sync ${fromNow(data.lastSyncedAt)}`}
        </p>
      </div>
      <button
        type="button"
        aria-label="Sync now"
        title="Sync now"
        onClick={() => syncNow.mutate()}
        disabled={syncNow.isPending}
        className="rounded p-1 text-fg-subtle hover:bg-strong disabled:opacity-50"
      >
        <RefreshCw className={cn("size-3.5", syncNow.isPending && "animate-spin")} />
      </button>
    </div>
  );
}

function UserCard() {
  const session = useSession();
  const logout = useLogout();
  return (
    <div className="flex items-center justify-between gap-2 px-1">
      <div className="min-w-0">
        <p className="truncate text-sm font-medium">{session.user.fullName}</p>
        <div className="mt-0.5 flex items-center gap-1.5">
          <Badge tone="brand">{ROLE_LABEL[session.user.role]}</Badge>
          <Badge tone={session.mode === "online" ? "success" : "warning"}>
            {session.mode === "online" ? "Online" : "Offline"}
          </Badge>
        </div>
      </div>
      <Button variant="ghost" size="sm" aria-label="Sign out" title="Sign out" onClick={() => logout.mutate()} loading={logout.isPending}>
        {!logout.isPending && <LogOut className="size-4" />}
      </Button>
    </div>
  );
}
