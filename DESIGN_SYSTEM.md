# Musique Design System

This document is the canonical source of truth for the visual language, design tokens, layout geometry, shared components, and interaction patterns used across **Musique** (`frontend/`).

Every UI page, component, form, modal, chart, and workflow—across **Public Landing**, **Auth**, **Student**, **Teacher**, and **Organisation Admin** views—must adhere to this specification.

---

## 1. Visual Identity & Aesthetic Principles

Musique uses a warm, high-contrast **editorial paper & ink** aesthetic designed to make pitch/rhythm analysis approachable while keeping coaching tools crisp and legible:

- **Warm Parchment Canvas (`#EDE6D8`)** paired with **Warm Ivory Cards (`#FFFDF7`)** and **Crisp Ink Borders (`rgba(20, 20, 20, 0.85)`)**.
- **Butter (`#F4EE9C`)** for active navigation states, interactive emphasis, badges, and positive highlights.
- **Ember (`#D9541E`)** as the signature diamond brand accent, live recording indicator, and attention/error highlight.
- **Forest Sage (`#3F7D52`)** for positive metrics, completed tasks, teacher feedback readiness, and high-score indicators.
- **Pill & Soft-Rounded Geometry**: `999px` pill buttons, badges, and nav items paired with `22px`–`28px` rounded card/sidebar containers.

---

## 2. Colour Tokens (`frontend/src/index.css` `@theme`)

| Token | Hex / Value | Usage |
| :--- | :--- | :--- |
| `--color-bg-primary` | `#EDE6D8` | Main viewport background (Warm Parchment) |
| `--color-bg-sidebar` | `#FBF8F1` | Sidebar & mobile nav drawer background |
| `--color-bg-secondary` | `#F6F1E6` | Row hover & subtle nested surfaces |
| `--color-bg-card` | `#FFFDF7` | Primary card & topbar background (Ivory) |
| `--color-bg-card-hover` | `#F6F1E6` | Interactive card hover |
| `--color-bg-input` | `#FBF8F1` | Input, select, textarea, and inset code backgrounds |
| `--color-border` | `rgba(20, 20, 20, 0.85)` | Primary card, topbar, sidebar & pill borders |
| `--color-border-soft` | `rgba(20, 20, 20, 0.12)` | Inner row dividers & chart/panel separators |
| `--color-border-hover` | `rgba(20, 20, 20, 0.35)` | Input field borders & secondary containers |
| `--color-ink` | `#141414` | Primary headings, `.btn-primary` fill, sharp borders |
| `--color-ivory` | `#FFFDF7` | High-contrast text on Ink/Ember & primary cards |
| `--color-butter` / `--color-accent-bg` | `#F4EE9C` | Active sidebar item, `.h-badge`, `.bk-icon`, `.btn-butter` |
| `--color-ember` / `--color-accent-hover` | `#D9541E` | Diamond accents, brand dot, errors, overdue/pending alerts |
| `--color-sand` | `#E3D9C6` | Alternating editorial tiles & calm surface contrast |
| `--color-success` / `--color-sage` | `#3F7D52` | Completed steps, reviewed status, positive deltas |
| `--color-warning` | `#B7791F` | Moderate warnings |
| `--color-error` / `--color-rose` | `#D9541E` | Errors, destructive confirms, high-severity drift zones |
| `--color-error-dim` | `rgba(217, 84, 30, 0.14)` | Error alert subtle tint |

### Text Hierarchy
| Token | Value | Usage |
| :--- | :--- | :--- |
| `--color-text-primary` | `#141414` | Page titles, metric figures, emphasis labels |
| `--color-text-body` | `#1F1F1F` | Default body text |
| `--color-text-secondary` | `#2A2A2A` | Primary list item text & descriptions |
| `--color-text-soft` | `#3A3833` | Bar chart labels, secondary interactive text |
| `--color-text-dim` | `#5A574F` | Page subtitles (`page-sub`), card subcopy, metric labels |
| `--color-text-muted` | `#6E6A60` | Metadata, chart axis ticks |
| `--color-text-faint` | `#8A8476` | Placeholders, nav section labels, helper captions |

---

## 3. Typography (`frontend/index.html` + `frontend/src/index.css`)

Loaded via Google Fonts:
- **Display Font (`--font-display`)**: `Space Grotesk` (`400`, `500`, `600`, `700`), tracking `-0.02em` (`h1`, `h2`, `h3`, `.font-display`).
- **Body / UI Font (`--font-sans`)**: `Inter` (`300`, `400`, `500`, `600`).

### Standard Type Scale
- **Page Title (`.page-title`)**: `Space Grotesk`, `30px` (`line-height: 1.1`, `letter-spacing: -0.03em`, `font-weight: 500`).
- **Page Subtitle (`.page-sub`)**: `Inter`, `13px`, `--color-text-dim`.
- **Card Title (`.card-title`)**: `11px`, uppercase, `letter-spacing: 0.12em`, `font-weight: 600`, prefixed automatically with an `8px × 8px` rotated Ember diamond (`.card-title::before`).
- **Section Label (`.section-label`)**: `11px`, uppercase, `letter-spacing: 0.12em`, `font-weight: 600`, `#D9541E`.
- **Input Label (`.input-label`)**: `11px`, uppercase, `letter-spacing: 0.08em`, `font-weight: 600`, `#141414`.
- **Metric Value (`.metric-val`)**: `Space Grotesk`, `32px`, `letter-spacing: -0.03em`.

---

## 4. Radii, Borders, Spacing & Shadows

- **Outer Cards (`.card`)**: `border-radius: 22px`, `padding: 1.4rem`, `border: 1px solid rgba(20, 20, 20, 0.85)`, `background: #FFFDF7`.
- **Metric Cards (`.metric`) & Mini Breakdown Cards (`.bk-card`)**: `border-radius: 20px`, `1px solid rgba(20, 20, 20, 0.85)`, hover `translateY(-2px)` with `--shadow-card` (`0 1px 0 rgba(20,20,20,0.9), 0 10px 24px -18px rgba(20,20,20,0.45)`).
- **Nested / Inset Containers**: `rounded-2xl` (`16px`) on `#F3EDE1` / `#F6F1E6` (`--color-bg-secondary`) with soft border `border-border-soft` (`rgba(20, 20, 20, 0.12)` or `rgba(20, 20, 20, 0.2)`). Avoid putting harsh `0.85` ink borders on small nested list cards when `border-border-soft` maintains hierarchy cleanly.
- **Buttons & Navigation Pills**: `border-radius: 999px`.
- **Inputs, Selects & Textareas (`.input-field`)**: `border-radius: 14px`, `padding: 11px 14px`, focus halo `0 0 0 3px rgba(244, 238, 156, 0.9)`.
- **Focus Ring (Accessibility)**: `2px solid #D9541E`, `outline-offset: 2px` on `:focus-visible`.

---

## 5. Layout & Responsive Shell Rules

### Authenticated Application Shell ([Layout.tsx](file:///Users/kumararumugam/Desktop/musique/frontend/src/components/Layout.tsx))
- **Floating Topbar**: Sticky top wrapper (`px-3 md:px-6 pt-3 bg-bg-primary/85 backdrop-blur-md`) containing an `h-14 rounded-full border border-[#141414] bg-[#FFFDF7]` bar:
  - Left: Mobile menu button (`< lg`), rotated ember diamond + `musique.` logo, optional sage studio pill (`organisation_name`).
  - Right: Butter role pill (`Teacher` / `Student` / `Org Admin`), user display name, `.avatar-pill` (`32px` Butter circle with Ink border), and sign-out icon button.
- **Desktop Sidebar (`lg:`)**: `240px` column, `sticky top-24 h-[calc(100vh-7rem)] rounded-[28px] border border-[#141414] bg-bg-sidebar`:
  - Navigation items (`.nav-item`): `rounded-full`, active state `#F4EE9C` Butter background with `#141414` border.
  - Pending counters (`Reviews` for teachers, `Assignments` for students): Ember `#D9541E` pill badge with `#FFFDF7` numeral.
  - Organisation block (when present): `rounded-2xl border border-[#141414] bg-[#F4EE9C]`.
  - Student `Last practice` widget: `rounded-2xl border border-[#141414]/20 bg-[#F3EDE1]` with Forest Sage progress bar.
- **Mobile Navigation (`< lg`)**: Collapsible `rounded-3xl border border-[#141414] bg-bg-sidebar` drawer sticky below topbar.
- **Main Content Area**: Centered `max-w-[1120px] mx-auto px-5 py-6 md:px-8 md:py-6`.

### Public Landing & Auth Shell ([Landing.tsx](file:///Users/kumararumugam/Desktop/musique/frontend/src/pages/Landing.tsx), [Login.tsx](file:///Users/kumararumugam/Desktop/musique/frontend/src/pages/Login.tsx), [Register.tsx](file:///Users/kumararumugam/Desktop/musique/frontend/src/pages/Register.tsx))
- Unauthenticated visitors on `/` see `Landing` (`max-w-[1240px]`, pill navbar, **Soundcheck independent-practice Hero** on Parchment `#EDE6D8` with `"Every voice has room to grow."` and `SoundcheckPreview`, followed by a full-width Sand `#E3D9C6` `"Better practice, together."` chapter containing high-contrast Ivory/Linen Student (`Join your class`) & Teacher (`Create a class`) workflow cards and 3 compact capability preview tiles, `#about`, how-it-works grid, dark Ink `#141414` AI feature band with Butter `#F4EE9C` highlight card, progress bar chart card, `#pricing` (`PricingSection`: Planned Pricing + 30-day free trial callout, 3 plan cards distinguishing Independent Singer vs. paid Teacher Basic & Student Classes plans, expandable Pricing FAQ), Butter CTA banner, `#contact` Ivory Contact Us section, Ivory footer). Supports `/register?role=teacher` pre-selection from teacher CTAs.
- Signed-in visitors on `/` render their role-specific dashboard inside `Layout` without flashing `Landing`.

---

## 6. Shared Component Catalogue (`frontend/src/components/`)

Future features **must** reuse these shared components before introducing new UI primitives:

| Component | Purpose & Styling Contract |
| :--- | :--- |
| `Layout` | Authenticated floating pill topbar + sticky rounded sidebar (`NAV_BY_ROLE`). Accepts `{children}` or `<Outlet />`. |
| `ProtectedRoute` | Hydration-safe JWT auth guard redirecting signed-out users to `/login`. |
| `ErrorBoundary` | Recoverable error card displaying error title (`!text-error`) and dashboard return button. |
| `StatusBadge` | Role-aware (`audience?: "teacher" \| "student"`) status pills with non-color glyphs (`✓`, `●`, `⏱`, `!`, `✎`, `◌`). |
| `ConfirmButton` | Two-step inline destructive confirmation (`label` → `Confirm?` / `Cancel`) styled with Ember `#D9541E`. |
| `CopyCodePill` | Interactive join/studio code pill with clipboard copy and Forest Sage `"Copied ✓"` feedback. |
| `SetupChecklist` | Dismissible `localStorage`-persisted onboarding checklist (`#3F7D52` sage heading & completion badges, `#F3EDE1` step rows). |
| `AudioRecorder` | Browser `MediaRecorder` control: Ink start mic button (`#141414` + `#FFFDF7` icon), pulsing Ember stop button (`#D9541E` + `#FFFDF7` icon), preview playback & re-record action. |
| `SecureAudioPlayer` | Authenticated Blob audio player with Ink play button, Sand track (`#F3EDE1`), Forest Sage progress (`#3F7D52`), Ember markers (`#D9541E`), keyboard scrub (`ArrowLeft`/`ArrowRight`/`Space`), and teacher timestamp range capture. |
| `ScoreGauge` | Animated SVG ring using solid Charcoal (`#141414`) progress arc on pale neutral (`#EFE8DA`) track (zero gradients), explicit threshold ratings (`Excellent`, `Great`, `Good`, `Fair`, `Needs Improvement`), and `-- / Unavailable` state when a metric is missing. |
| `AssessmentScoreGrid` | Reusable 4-metric responsive grid (`Overall Match` / configurable `overallLabel`, `Pitch Accuracy`, `Rhythm Accuracy`, `Tempo Match`) wrapping `ScoreGauge` across Student, Teacher, and Soundcheck preview summaries. |
| `ComparisonPitchGraph` | Recharts Reference vs. Student Pitch Contour reused from the redesign: dashed muted grey teacher line (`#8A8476`), Forest Sage (`#3F7D52`) student voice line, burnt-orange (`#D9541E`) divergence bands, unvoiced gap preservation, Hz/cents tooltip, click-to-seek student recording, divergence-to-observation drawer, and explicit unavailable state when reference data is missing. |
| `WaveformViewer` / `ComparisonWaveform` | Canvas amplitude visualisations on `#F3EDE1` tracks with `#3F7D52` teacher comment markers & `#D9541E` difference highlights. |
| `PitchWaveformVisualisation` | Reusable toggle wrapper (`defaultExpanded = true`) pairing `ComparisonPitchGraph` + `ComparisonWaveform` / `WaveformViewer` inside Automated Musique Assessment surfaces (no separate Timestamped Pitch Map). |
| `ComparisonReport` | Automated Musique Assessment report ordered consistently as: (1) Deterministic metrics + AI explanation (`AutomatedAssessmentInsights`, optionally `alwaysExpandedAi`), (2) side-by-side **Sections Differing From Reference** & **Suggested Practice Focus**, (3) **Detailed Pitch & Waveform Visualisation** header with **Hide/Show charts** toggle controlling only the charts (`Reference vs. Student Pitch Contour` + `Waveform Comparison`). |
| `AutomatedAssessmentInsights` | Grounded AI explanation panel handling 6 explicit lifecycle states (`not_started` with `Generate AI Insights`, `queued`/`processing` with single solid Forest Sage `#3F7D52` indeterminate loading bar on `#EFE8DA` track, `completed` summary header with collapsible `"View full report"` dropdown — or always-expanded full report via `alwaysExpanded` — revealing per-dimension details, strengths/improvements, observations, optional practice drills via `showPracticeFocus`, and private teacher insights, `failed` / poll timeout with `Check Status` + `Retry AI Insights`, and `unavailable`), powered by `useAiPollingState`. |
| `StudentLatestAssessmentCard` | Student dashboard editorial card surfacing latest deterministic scores, validity-gated key/steadiness badges, previous-attempt delta, AI coaching focus, and deep links to flagged timestamps. |
| `TeacherAssessmentOverview` | Teacher dashboard assessment hub highlighting attention-needed students (`#D9541E`), four-metric score pills, recurring patterns, next-lesson suggestions, and clickable timestamp review links. |
| `MistakeTimeline` | Chronological issue cards sorted by timestamp with sage/ink/ember severity tags. |
| `SoundcheckPreview` | Editorial Soundcheck assessment preview card (`bg-ivory`, `border-ink`, `rounded-[26px]`) reusing `AssessmentScoreGrid` (`size={88}`, four consistent Charcoal `#141414` ring charts for `Overall Score`, `Pitch Accuracy`, `Rhythm Accuracy`, `Tempo Match`), pipeline-derived SVG reference-vs-recorded contour with Ember `#D9541E` drift band (`frontend/src/data/soundcheckSample.ts`), and side-by-side Areas to Improve / Suggested Practice Focus panels. |
| `KeyModeSelector` / `KeyModeBadge` | Shared key-policy selector (`exact_key`, `allow_octave`, `allow_transposition`) and semantic status badge (`#F4EE9C` Butter active option cards on `#FBF8F1` surfaces; Ember/Sage/Ivory `.h-badge` indicators) shared across teacher assignment setup, assignment detail headers, comparison reports, and independent Soundchecks. |
| `PricingSection` | Editorial pre-launch Pricing showcase (`#pricing`) on `Landing`: `Planned Pricing · Coming Soon` & `30-day free trial for everyone` Butter callouts, 3-column plan grid distinguishing `Independent Singer` (`FREE FOREVER`, Ivory card) from paid Classes plans (`Teacher Basic` ₹499/month & `Student` ₹100/month), extensible `onSelectPlan`/`billingEnabled` props for future checkout integration without redesign, and collapsible Pricing FAQ (`PRICING_PLANS` & `PRICING_FAQ` exported data). |

---

## 7. Governance for Future Features

1. **Reuse First**: Use existing CSS classes (`.card`, `.card-title`, `.metric`, `.btn-primary`, `.btn-secondary`, `.btn-butter`, `.input-field`, `.input-label`, `.history-item`, `.h-badge`) and `frontend/src/components/` primitives.
2. **Preserve Semantic Mapping**:
   - Pending attention / errors / alerts / destructive confirm → **Ember (`#D9541E`)** / `#B23A0E` text on subtle `rgba(217,84,30,0.14–0.22)` background.
   - Completed / reviewed / healthy scores → **Forest Sage (`#3F7D52`)**.
   - Active highlights / callouts / code pills → **Butter (`#F4EE9C`)** or **Sand (`#F3EDE1`)**.
3. **Document New Patterns**: Any new reusable UI component or CSS token added in `frontend/src/` must be documented in this file before completion.
