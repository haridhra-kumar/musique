import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import MyRecordings from "@/views/MyRecordings";

export const Route = createFileRoute("/_app/recordings")({
  head: () => ({
    meta: [
      { title: "My recordings — Musique" },
      { name: "description", content: "My recordings in Musique, your AI performance coach." },
      { property: "og:title", content: "My recordings — Musique" },
      { property: "og:description", content: "My recordings in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <MyRecordings />
    </ErrorBoundary>
  );
}
