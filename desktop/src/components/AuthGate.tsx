import type { ReactNode } from "react";

import { Alert, Spinner } from "@/components/ui/Feedback";
import { useAuthState } from "@/hooks/useAuth";
import { LoginPage } from "@/pages/LoginPage";

/** Shows the sign-in page until there is a session. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { data, error, isPending } = useAuthState();
  if (isPending) return <Spinner label="Loading…" className="h-full justify-center" />;
  if (error) {
    return (
      <div className="mx-auto mt-24 max-w-md">
        <Alert tone="error" title="Could not read sign-in state">
          {String(error)}
        </Alert>
      </div>
    );
  }
  if (!data.session) return <LoginPage state={data} />;
  return children;
}
