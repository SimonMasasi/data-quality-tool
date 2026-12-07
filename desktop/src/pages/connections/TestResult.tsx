import { Alert } from "@/components/ui/Feedback";
import type { ConnectionTestResult } from "@/services/connections";

export function TestResult({
  result,
  error,
  className,
}: {
  result?: ConnectionTestResult;
  error?: string;
  className?: string;
}) {
  if (error) {
    return (
      <Alert tone="error" className={className}>
        {error}
      </Alert>
    );
  }
  if (!result) return null;
  if (!result.ok) {
    return (
      <Alert tone="error" title="Connection failed" className={className}>
        {result.error}
      </Alert>
    );
  }
  const details = [result.serverVersion && `server ${result.serverVersion}`, `${result.latencyMs} ms`]
    .filter(Boolean)
    .join(" · ");
  return (
    <div className={className}>
      <Alert tone="success" title="Connected">
        {details}
      </Alert>
      {result.writeAccess === "detected" && (
        <Alert tone="warning" title="This account can modify data" className="mt-2">
          The tool never writes to your database and opens every session read-only, but a dedicated read-only
          account is safer.
        </Alert>
      )}
    </div>
  );
}
