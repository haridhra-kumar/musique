import { createFileRoute } from "@tanstack/react-router";
import AppShell from "@/components/AppShell";

export const Route = createFileRoute("/_app")({
  // Session lives in browser storage, so this renders in the browser only.
  ssr: false,
  component: AppShell,
});
