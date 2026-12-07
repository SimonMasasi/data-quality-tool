import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Toaster } from "react-hot-toast";

import App from "@/App";
import { initTheme } from "@/lib/theme";
import { isEngineError } from "@/services/engine";
import "@/index.css";

initTheme();

// Any call that finds the session gone (signed out elsewhere, offline access
// expired, account revoked) sends the user back to the sign-in screen.
const onError = (error: Error) => {
  if (isEngineError(error, "signin_required")) {
    void queryClient.invalidateQueries({ predicate: (q) => q.queryKey[2] === "auth" });
  }
};

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      // Don't retry client errors (validation, auth, not found); retry transient ones once.
      retry: (count, error) => !(isEngineError(error) && error.status < 500) && count < 1,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
      <Toaster position="bottom-right" toastOptions={{ className: "text-sm dark:bg-slate-800! dark:text-slate-100!" }} />
    </QueryClientProvider>
  </StrictMode>,
);
