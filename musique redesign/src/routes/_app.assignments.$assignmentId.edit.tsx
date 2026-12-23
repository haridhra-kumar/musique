import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import CreateAssignmentPage from "@/views/CreateAssignmentPage";

export const Route = createFileRoute("/_app/assignments/$assignmentId/edit")({
  head: () => ({
    meta: [
      { title: "Edit assignment — Musique" },
      { name: "description", content: "Edit assignment in Musique, your AI performance coach." },
      { property: "og:title", content: "Edit assignment — Musique" },
      { property: "og:description", content: "Edit assignment in Musique, your AI performance coach." },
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
