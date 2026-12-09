import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import SubmissionReviewPage from "@/views/SubmissionReviewPage";

export const Route = createFileRoute("/_app/submissions/$submissionId")({
  head: () => ({
    meta: [
      { title: "Submission — Musique" },
      { name: "description", content: "Submission in Musique, your AI performance coach." },
      { property: "og:title", content: "Submission — Musique" },
      { property: "og:description", content: "Submission in Musique, your AI performance coach." },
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
