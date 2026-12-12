import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import Upload from "@/views/Upload";

export const Route = createFileRoute("/_app/upload")({
  head: () => ({
    meta: [
      { title: "Upload a performance — Musique" },
      { name: "description", content: "Upload a performance in Musique, your AI performance coach." },
      { property: "og:title", content: "Upload a performance — Musique" },
      { property: "og:description", content: "Upload a performance in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <Upload />
    </ErrorBoundary>
  );
}
