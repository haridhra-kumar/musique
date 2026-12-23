import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import CreateAssignmentPage from "@/views/CreateAssignmentPage";

export const Route = createFileRoute("/_app/assignments/new")({
  head: () => ({
    meta: [
      { title: "New assignment — Musique" },
      { name: "description", content: "New assignment in Musique, your AI performance coach." },
      { property: "og:title", content: "New assignment — Musique" },
      { property: "og:description", content: "New assignment in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <CreateAssignmentPage />
    </ErrorBoundary>
  );
}
