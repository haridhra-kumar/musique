import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import Progress from "@/views/Progress";

export const Route = createFileRoute("/_app/progress")({
  head: () => ({
    meta: [
      { title: "Progress — Musique" },
      { name: "description", content: "Progress in Musique, your AI performance coach." },
      { property: "og:title", content: "Progress — Musique" },
      { property: "og:description", content: "Progress in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <Progress />
    </ErrorBoundary>
  );
}
