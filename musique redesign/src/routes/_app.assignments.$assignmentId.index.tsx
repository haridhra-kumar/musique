import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import AssignmentDetailPage from "@/views/AssignmentDetailPage";

export const Route = createFileRoute("/_app/assignments/$assignmentId/")({
  head: () => ({
    meta: [
      { title: "Assignment — Musique" },
      { name: "description", content: "Assignment in Musique, your AI performance coach." },
      { property: "og:title", content: "Assignment — Musique" },
      { property: "og:description", content: "Assignment in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <AssignmentDetailPage />
    </ErrorBoundary>
  );
}
