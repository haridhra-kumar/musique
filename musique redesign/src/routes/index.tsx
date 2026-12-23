import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import AppShell from "@/components/AppShell";
import HomePage from "@/views/HomePage";
import Landing from "@/views/Landing";
import { useAuthStore } from "@/stores/auth";

export const Route = createFileRoute("/")({
  // Session lives in browser storage, so this renders in the browser only.
  ssr: false,
  head: () => ({
    meta: [
      { title: "Musique — AI performance coach for musicians" },
      { name: "description", content: "Record, get instant pitch, rhythm and tempo scores, and learn from timestamped teacher feedback." },
      { property: "og:title", content: "Home — Musique" },
      { property: "og:description", content: "Record, get instant pitch, rhythm and tempo scores, and learn from timestamped teacher feedback." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Index,
});

// Home sits outside the _app layout (only one file may claim /), so it renders the shell itself.
function Index() {
  const token = useAuthStore((s) => s.token);
  // Signed-out visitors see the public landing page; signed-in users get their dashboard.
  if (!token) return <Landing />;
  return (
    <AppShell>
      <ErrorBoundary>
        <HomePage />
      </ErrorBoundary>
    </AppShell>
  );
}
