<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.

## What Lovable manages

Rules outside this block are the project's own. Change the pieces below in
Lovable, not by hand. With the [Lovable MCP](https://mcp.lovable.dev)
connected, `send_message` asks Lovable to do it; otherwise ask the user to
use the editor.

- **Database.** Do not add or edit `supabase/migrations/` or `drizzle/`.
  Ask Lovable to change the schema.
- **Generated files.** Do not edit a file whose header says it is automatically
  generated.
- **AI gateway.** Keep model calls on Lovable's gateway, and keep
  `LOVABLE_API_KEY` out of browser code.
- **Connectors.** Lovable provides native connectors. `list_connectors` shows
  which are enabled; `add_connector` only returns the dashboard link. When a
  connector is enabled, calls go through the connector gateway and need
  `LOVABLE_API_KEY`. When Lovable does not provide one, users can bring their
  own key and store it in Secrets.
- **Secrets.** Lovable manages them. Do not put secret values in the repo.
<!-- LOVABLE:END -->

## Imported Musique frontend
- Pages live in src/views and keep a react-router-style API via src/lib/router-compat.tsx; route files in src/routes only wrap them. Why: faithful port of the imported app with minimal rewrites.
- Signed-in pages use the pathless `_app` layout (AppShell); `/` renders AppShell itself. Why: only one file may claim `/`.
- App routes set `ssr: false` because the session token lives in localStorage. Why: avoids hydration mismatches.
- All data comes from the external Musique API at VITE_API_URL (src/lib/api.ts). Why: backend was not part of the import.
- tsconfig has noUncheckedIndexedAccess, noPropertyAccessFromIndexSignature and exactOptionalPropertyTypes off. Why: imported code was written without them.
- recharts pinned to v2. Why: imported charts and shadcn chart use the v2 API.
- Visual system: warm cream/ivory surfaces, black 1px outlines, butter-yellow highlights, burnt-orange diamond accents, Space Grotesk headings; tokens and shared classes live in src/styles.css. Why: redesign based on the user's Musmentor reference.
- `/` shows the public Landing view when signed out and the role dashboard when signed in. Why: landing must render without a backend while keeping the existing home route.
