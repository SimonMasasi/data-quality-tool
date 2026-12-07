import { createHashRouter, RouterProvider } from "react-router";

import { AuthGate } from "@/components/AuthGate";
import { EngineGate } from "@/components/EngineGate";
import { AppLayout } from "@/layouts/AppLayout";
import { ConnectionsPage } from "@/pages/connections/ConnectionsPage";
import { ExplorerPage } from "@/pages/connections/ExplorerPage";
import { DashboardPage } from "@/pages/DashboardPage";

// Hash routing: the bundled app is served from a custom protocol, where
// deep links must not depend on server-side fallbacks.
const router = createHashRouter([
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "connections", element: <ConnectionsPage /> },
      { path: "connections/:connectionId", element: <ExplorerPage /> },
    ],
  },
]);

export default function App() {
  return (
    <EngineGate>
      <AuthGate>
        <RouterProvider router={router} />
      </AuthGate>
    </EngineGate>
  );
}
