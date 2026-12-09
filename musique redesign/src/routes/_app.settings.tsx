import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import Settings from "@/views/Settings";

export const Route = createFileRoute("/_app/settings")({
  head: () => ({
    meta: [
      { title: "Settings — Musique" },
      { name: "description", content: "Settings in Musique, your AI performance coach." },
      { property: "og:title", content: "Settings — Musique" },
      { property: "og:description", content: "Settings in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <Settings />
    </ErrorBoundary>
  );
}
