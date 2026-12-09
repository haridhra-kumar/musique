import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import ClassDetailPage from "@/views/ClassDetailPage";

export const Route = createFileRoute("/_app/classes/$classId")({
  head: () => ({
    meta: [
      { title: "Class — Musique" },
      { name: "description", content: "Class in Musique, your AI performance coach." },
      { property: "og:title", content: "Class — Musique" },
      { property: "og:description", content: "Class in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <ClassDetailPage />
    </ErrorBoundary>
  );
}
