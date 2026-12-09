import { createFileRoute } from "@tanstack/react-router";
import Register from "@/views/Register";

export const Route = createFileRoute("/register")({
  // Session lives in browser storage, so this renders in the browser only.
  ssr: false,
  head: () => ({
    meta: [
      { title: "Create account — Musique" },
      { name: "description", content: "Create account in Musique, your AI performance coach." },
      { property: "og:title", content: "Create account — Musique" },
      { property: "og:description", content: "Create account in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Register,
});
