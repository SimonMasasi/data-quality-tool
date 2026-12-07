import { CheckCircle2, Loader2, RotateCcw, XCircle } from "lucide-react";
import { useState } from "react";

import { useEngineStatus, useSystemInfo } from "@/hooks/useEngine";
import { cn } from "@/lib/cn";
import { restartEngine, type EngineReady } from "@/services/engine";

export function EngineStatusCard() {
  const { data: status, error } = useEngineStatus();

  if (error) return <Panel tone="error" title="Cannot reach the desktop shell" detail={String(error)} />;
  if (!status || status.state === "starting") {
    const attempt = status?.state === "starting" ? status.attempt : 1;
    return (
      <Panel
        tone="pending"
        title="Starting analysis engine…"
        detail={attempt > 1 ? `Restart attempt ${attempt}` : "The first launch can take a little longer."}
      />
    );
  }
  if (status.state === "failed") {
    return <Panel tone="error" title="Analysis engine stopped" detail={status.message} action={<RestartButton />} />;
  }
  return <ReadyPanel engine={status} />;
}

function ReadyPanel({ engine }: { engine: EngineReady }) {
  const info = useSystemInfo(engine);
  const libraries = info.data?.libraries ?? [];
  const broken = libraries.filter((lib) => !lib.ok);

  return (
    <Panel
      tone={broken.length ? "error" : "ok"}
      title="Engine connected"
      detail={`Engine v${engine.version} · pid ${engine.pid}`}
    >
      {info.isPending && <p className="text-sm text-fg-subtle">Checking data libraries…</p>}
      {info.error && <p className="text-sm text-red-700 dark:text-red-400">Self-check failed: {String(info.error)}</p>}
      {libraries.length > 0 && (
        <ul className="mt-4 grid grid-cols-2 gap-x-6 gap-y-1.5 text-sm sm:grid-cols-3">
          {libraries.map((lib) => (
            <li key={lib.name} className="flex items-center gap-2" title={lib.error ?? undefined}>
              {lib.ok ? (
                <CheckCircle2 className="size-4 shrink-0 text-emerald-600 dark:text-emerald-400" aria-label="ok" />
              ) : (
                <XCircle className="size-4 shrink-0 text-red-600 dark:text-red-400" aria-label="failed" />
              )}
              <span className="font-medium">{lib.name}</span>
              <span className="truncate text-fg-subtle">{lib.version}</span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function RestartButton() {
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy}
      onClick={() => {
        setBusy(true);
        void restartEngine().finally(() => setBusy(false));
      }}
      className="inline-flex items-center gap-1.5 rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-60"
    >
      <RotateCcw className="size-4" /> Restart engine
    </button>
  );
}

const TONES = {
  ok: { ring: "border-emerald-200 dark:border-emerald-900/60", icon: <CheckCircle2 className="size-5 text-emerald-600 dark:text-emerald-400" /> },
  pending: { ring: "border-line", icon: <Loader2 className="size-5 animate-spin text-brand-500" /> },
  error: { ring: "border-red-200 dark:border-red-900/60", icon: <XCircle className="size-5 text-red-600 dark:text-red-400" /> },
} as const;

function Panel({
  tone,
  title,
  detail,
  action,
  children,
}: {
  tone: keyof typeof TONES;
  title: string;
  detail?: string;
  action?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <section className={cn("rounded-xl border bg-surface p-5 shadow-sm", TONES[tone].ring)} role="status">
      <div className="flex items-start gap-3">
        {TONES[tone].icon}
        <div className="min-w-0 flex-1">
          <h2 className="font-semibold">{title}</h2>
          {detail && <p className="mt-0.5 break-words text-sm text-fg-muted">{detail}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
