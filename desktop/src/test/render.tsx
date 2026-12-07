import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";

import { EngineContext } from "@/hooks/engineContext";
import type { EngineReady } from "@/services/engine";

export const TEST_ENGINE: EngineReady = { state: "ready", baseUrl: "http://127.0.0.1:1", token: "t", version: "0.1.0", pid: 1 };

/** Render inside the providers every page expects: query client, ready engine, router. */
export function renderWithEngine(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <EngineContext.Provider value={TEST_ENGINE}>
        <MemoryRouter>{ui}</MemoryRouter>
      </EngineContext.Provider>
    </QueryClientProvider>,
  );
}
