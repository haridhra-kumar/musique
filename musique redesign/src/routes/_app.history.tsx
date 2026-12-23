import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import History from "@/views/History";

export const Route = createFileRoute("/_app/history")({
  head: () => ({
    meta: [
      { title: "History — Musique" },
      { name: "description", content: "History in Musique, your AI performance coach." },
      { property: "og:title", content: "History — Musique" },
      { property: "og:description", content: "History in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <History />
    </ErrorBoundary>
  );
}
