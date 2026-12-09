import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import Results from "@/views/Results";

export const Route = createFileRoute("/_app/results/$jobId")({
  head: () => ({
    meta: [
      { title: "Analysis results — Musique" },
      { name: "description", content: "Analysis results in Musique, your AI performance coach." },
      { property: "og:title", content: "Analysis results — Musique" },
      { property: "og:description", content: "Analysis results in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <Results />
    </ErrorBoundary>
  );
}
