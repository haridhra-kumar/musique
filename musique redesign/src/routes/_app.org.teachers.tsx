import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import OrgMembersPage from "@/views/OrgMembersPage";

export const Route = createFileRoute("/_app/org/teachers")({
  head: () => ({
    meta: [
      { title: "Teachers — Musique" },
      { name: "description", content: "Teachers in Musique, your AI performance coach." },
      { property: "og:title", content: "Teachers — Musique" },
      { property: "og:description", content: "Teachers in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <OrgMembersPage mode="teachers" />
    </ErrorBoundary>
  );
}
