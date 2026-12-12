import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import ReviewsQueuePage from "@/views/ReviewsQueuePage";

export const Route = createFileRoute("/_app/reviews/")({
  head: () => ({
    meta: [
      { title: "Reviews — Musique" },
      { name: "description", content: "Reviews in Musique, your AI performance coach." },
      { property: "og:title", content: "Reviews — Musique" },
      { property: "og:description", content: "Reviews in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <ReviewsQueuePage />
    </ErrorBoundary>
  );
}
