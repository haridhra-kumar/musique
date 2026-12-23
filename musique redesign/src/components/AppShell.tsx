import type { ReactNode } from "react";
import ProtectedRoute from "./ProtectedRoute";
import Layout from "./Layout";

// Signed-in pages: auth check plus the sidebar layout (child routes render in its <Outlet />).
export default function AppShell({ children }: { children?: ReactNode }) {
  return (
    <ProtectedRoute>
      <Layout>{children}</Layout>
    </ProtectedRoute>
  );
}
