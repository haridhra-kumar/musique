import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import OrgMembersPage from "@/views/OrgMembersPage";

export const Route = createFileRoute("/_app/org/students")({
  head: () => ({
    meta: [
      { title: "Students — Musique" },
      { name: "description", content: "Students in Musique, your AI performance coach." },
      { property: "og:title", content: "Students — Musique" },
      { property: "og:description", content: "Students in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <OrgMembersPage mode="students" />
    </ErrorBoundary>
  );
}
