import { createFileRoute } from "@tanstack/react-router";
import Login from "@/views/Login";

export const Route = createFileRoute("/login")({
  // Session lives in browser storage, so this renders in the browser only.
  ssr: false,
  head: () => ({
    meta: [
      { title: "Sign in — Musique" },
      { name: "description", content: "Sign in in Musique, your AI performance coach." },
      { property: "og:title", content: "Sign in — Musique" },
      { property: "og:description", content: "Sign in in Musique, your AI performance coach." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Login,
});
