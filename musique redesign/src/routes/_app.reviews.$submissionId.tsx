import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import SubmissionReviewPage from "@/views/SubmissionReviewPage";

export const Route = createFileRoute("/_app/reviews/$submissionId")({
  head: () => ({
    meta: [
      { title: "Review submission — Musique" },
      { name: "description", content: "Review submission in Musique, your AI performance coach." },
      { property: "og:title", content: "Review submission — Musique" },
      { property: "og:description", content: "Review submission in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <SubmissionReviewPage />
    </ErrorBoundary>
  );
}
