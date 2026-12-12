import { createFileRoute } from "@tanstack/react-router";
import ErrorBoundary from "@/components/ErrorBoundary";
import OrgSettingsPage from "@/views/OrgSettingsPage";

export const Route = createFileRoute("/_app/org/settings")({
  head: () => ({
    meta: [
      { title: "Studio settings — Musique" },
      { name: "description", content: "Studio settings in Musique, your AI performance coach." },
      { property: "og:title", content: "Studio settings — Musique" },
      { property: "og:description", content: "Studio settings in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Page,
});

function Page() {
  return (
    <ErrorBoundary>
      <OrgSettingsPage />
    </ErrorBoundary>
  );
}
