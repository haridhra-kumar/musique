import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import ClassesPage from "@/views/ClassesPage";

export const Route = createFileRoute("/_app/classes/")({
  head: () => ({
    meta: [
      { title: "Classes — Musique" },
      { name: "description", content: "Classes in Musique, your AI performance coach." },
      { property: "og:title", content: "Classes — Musique" },
      { property: "og:description", content: "Classes in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <ClassesPage />
    </ErrorBoundary>
  );
}
