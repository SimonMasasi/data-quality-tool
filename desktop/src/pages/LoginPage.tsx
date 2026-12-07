import { zodResolver } from "@hookform/resolvers/zod";
import { Server } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import toast from "react-hot-toast";
import { z } from "zod";

import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/Field";
import { Alert, Badge } from "@/components/ui/Feedback";
import { useLogin, useSetServerUrl } from "@/hooks/useAuth";
import type { AuthState } from "@/services/auth";
import { isEngineError } from "@/services/engine";

const schema = z.object({
  email: z.string().trim().min(1, "Enter your email").regex(/^[^@\s]+@[^@\s]+$/, "Enter a valid email"),
  password: z.string().min(1, "Enter your password"),
});
type Values = z.infer<typeof schema>;

export function LoginPage({ state }: { state: AuthState }) {
  const login = useLogin();
  const firstKnown = state.knownUsers[0];
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: firstKnown?.email ?? "", password: "" },
  });

  const onSubmit = form.handleSubmit((values) =>
    login.mutate(values, {
      onSuccess: (session) => {
        if (session.mode === "offline") {
          toast(`Signed in offline. Your work will sync when the server is reachable.`, { icon: "📴" });
        }
      },
      onError: () => form.setValue("password", ""),
    }),
  );

  const error = login.error;
  return (
    <div className="flex min-h-full items-center justify-center bg-canvas p-6">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <h1 className="text-xl font-semibold tracking-tight">Data Quality Tool</h1>
          <p className="mt-1 text-sm text-fg-subtle">Sign in with your institution account</p>
        </div>

        <form onSubmit={onSubmit} className="space-y-4 rounded-xl border border-line bg-surface p-6 shadow-sm" noValidate>
          {state.notice && !error && <Alert tone="warning">{state.notice}</Alert>}
          {error && <LoginError error={error} />}

          <Field label="Email" error={form.formState.errors.email?.message}>
            <Input type="email" autoComplete="username" autoFocus={!firstKnown} {...form.register("email")} />
          </Field>
          <Field label="Password" error={form.formState.errors.password?.message}>
            <Input
              type="password"
              autoComplete="current-password"
              autoFocus={Boolean(firstKnown)}
              {...form.register("password")}
            />
          </Field>
          <Button type="submit" className="w-full" loading={login.isPending}>
            Sign in
          </Button>

          {state.knownUsers.length > 0 && (
            <div className="border-t border-line-faint pt-3">
              <p className="mb-1.5 text-xs font-medium text-fg-subtle">Accounts on this device</p>
              <ul className="space-y-1">
                {state.knownUsers.map((u) => (
                  <li key={u.email}>
                    <button
                      type="button"
                      onClick={() => form.setValue("email", u.email)}
                      className="flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-subtle"
                    >
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{u.fullName}</span>
                        <span className="block truncate text-xs text-fg-subtle">{u.institutionName}</span>
                      </span>
                      {u.offlineAvailable ? (
                        <Badge tone="success">Offline ready</Badge>
                      ) : (
                        <Badge tone="neutral">Online only</Badge>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </form>

        <ServerSetting current={state.serverUrl} deviceId={state.deviceId} />
      </div>
    </div>
  );
}

function LoginError({ error }: { error: Error }) {
  if (isEngineError(error, "offline_first_signin")) {
    return (
      <Alert tone="warning" title="No connection to the server">
        The first sign-in on this device needs an internet connection. After that you can work offline.
      </Alert>
    );
  }
  if (isEngineError(error, "offline_access_withdrawn")) {
    return (
      <Alert tone="warning" title="Offline access withdrawn">
        Your administrator has changed your access. Connect to the internet and sign in.
      </Alert>
    );
  }
  if (isEngineError(error, "offline_lease_expired")) {
    return (
      <Alert tone="warning" title="Offline access expired">
        Connect to the internet and sign in to continue working.
      </Alert>
    );
  }
  return <Alert tone="error">{error.message}</Alert>;
}

function ServerSetting({ current, deviceId }: { current: string; deviceId: string }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(current);
  const save = useSetServerUrl();
  const valid = /^https?:\/\/\S+$/.test(value);

  if (!editing) {
    return (
      <div className="mt-4 flex items-center justify-center gap-2 text-xs text-fg-subtle">
        <Server className="size-3.5" />
        <span className="truncate">{current}</span>
        <button type="button" className="text-brand-600 dark:text-brand-300 hover:underline" onClick={() => setEditing(true)}>
          Change
        </button>
      </div>
    );
  }
  return (
    <div className="mt-4 rounded-lg border border-line bg-surface p-3">
      <Field label="Server address" hint={`Device ID ${deviceId.slice(0, 8)}…`}>
        <Input value={value} onChange={(e) => setValue(e.target.value)} placeholder="https://dq.example.org" />
      </Field>
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
          Cancel
        </Button>
        <Button
          size="sm"
          disabled={!valid}
          loading={save.isPending}
          onClick={() => save.mutate(value, { onSuccess: () => setEditing(false) })}
        >
          Save
        </Button>
      </div>
    </div>
  );
}
