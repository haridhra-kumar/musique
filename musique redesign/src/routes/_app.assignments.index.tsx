import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import AssignmentsPage from "@/views/AssignmentsPage";

export const Route = createFileRoute("/_app/assignments/")({
  head: () => ({
    meta: [
      { title: "Assignments — Musique" },
      { name: "description", content: "Assignments in Musique, your AI performance coach." },
      { property: "og:title", content: "Assignments — Musique" },
      { property: "og:description", content: "Assignments in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <AssignmentsPage />
    </ErrorBoundary>
  );
}
