import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import Settings from "@/views/Settings";

export const Route = createFileRoute("/_app/profile")({
  head: () => ({
    meta: [
      { title: "Profile — Musique" },
      { name: "description", content: "Profile in Musique, your AI performance coach." },
      { property: "og:title", content: "Profile — Musique" },
      { property: "og:description", content: "Profile in Musique, your AI performance coach." },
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
