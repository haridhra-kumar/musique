# Musique Project Development Instructions

## Mandatory Design System Compliance

1. **Read `DESIGN_SYSTEM.md` First**: Every future development task MUST read and follow [DESIGN_SYSTEM.md](./DESIGN_SYSTEM.md) before implementing any UI or frontend feature, even if the user prompt does not explicitly mention the design system.
2. **Universal Scope**: These visual and architectural standards apply across all future features, modules, pages, components, dashboards, forms, modals, alerts, charts, notifications, and workflows for every user role (`student`, `teacher`, `org_admin`, and public unauthenticated routes).
3. **Token & Pattern Reuse**: Any newly developed UI MUST use the existing CSS design tokens (`frontend/src/index.css`), typography (`Space Grotesk` + `Inter`), warm Parchment/Ivory/Ink/Butter/Ember/Forest Sage colour palette, spacing, borders, pill geometry, and layout patterns defined in `DESIGN_SYSTEM.md`. Do not introduce an alternate visual language or ad-hoc per-page styling.
4. **Shared Component System**: Reuse existing primitives under `frontend/src/components/` (`Layout`, `StatusBadge`, `ConfirmButton`, `CopyCodePill`, `SetupChecklist`, `SecureAudioPlayer`, `AudioRecorder`, `ScoreGauge`, `ComparisonReport`, chart components). When a new reusable UI pattern is needed, add it as a shared component inside `frontend/src/components/` rather than duplicating markup inside page files.
5. **Document New Patterns**: Any new visual token, surface variant, or reusable component pattern MUST remain consistent with the established Musique editorial aesthetic and MUST be documented in `DESIGN_SYSTEM.md`.
6. **Functionality & Reference Boundaries**: Keep existing backend API contracts, authentication, business logic, and audio analysis pipelines intact unless explicitly asked to change them. Keep `musique redesign/` untouched as historical visual reference; make active frontend changes in `frontend/`.
