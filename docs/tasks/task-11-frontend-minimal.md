# Task 11: minimal front end (PWA)

## Javier's literal request (2026-12-09)

> "Empieza con el front end mínimo"

(Said right after approving `DESIGN.md` and sending the logo SVG. His earlier decisions that apply: interface sober, Instapaper and Fluent style; cream palette in light mode and varied greys in dark mode; theme follows the system with no manual control; interface language selectable (English or Spanish) and independent of the news languages.)

## Why this is a large task

New module (`frontend/`), a new CI job, and it fixes how the browser reaches the API. It changes no table and no endpoint.

## Contract with the plan and the design

- Plan: `docs/superpowers/plans/2026-12-08-now-fase1-nucleo.md`, Task 11. Design: `DESIGN.md` (approved), every component follows it.
- Stack from the spec: React + TypeScript + Vite, PWA. Fonts self-hosted (`@fontsource-variable/source-serif-4`, OFL), no third-party request from the browser except the API.
- The API has no `/api` prefix and its paths collide with the page routes (`/stories/12`), so the front end calls `${VITE_API_BASE ?? "/api"}`: in development the Vite server proxies `/api` to the backend and strips the prefix; in production the reverse proxy does the same (Task 12).

## What this slice builds

1. **Screens:** Today (`/digest`, with the end-of-list sentence), Stories (7 days), Story (headline, count of **independent** sources, claims with numbered source markers that link to the real articles, "no source" label with dashed underline, sources panel, other coverage), Sources (profiles with provenance, no score), Reader (`/read`; refusal message and the original link when the source is `link_only`, nothing is stored), Settings (interface language).
2. **Design system in code:** the two palettes as role tokens (`prefers-color-scheme` only), type scale, 66-character measure, focus ring, reduced motion.
3. **Language:** one catalogue per language (English, Spanish); `lang` attribute on every piece of third-party text; browser language as default; the choice is stored on the device.
4. **Logo:** the Recraft SVG, cleaned (transparent background, one colour through `currentColor`, counter of the O as a real hole, content-credentials metadata removed) and used in the header and as the favicon.
5. **PWA:** manifest and a service worker that caches the app shell only; API responses and reader text are never cached by it.
6. **Tests:** Vitest for the pure logic (relative time, citation numbering, language choice) and Playwright end-to-end tests against the built app with the API mocked, plus axe (no serious or critical violations on every screen) in both colour schemes and both languages.
7. **CI:** a `frontend` job (install, type check, unit tests, build, end-to-end).

## Left out of this slice, on purpose

- **News-language filter (English, Spanish, both):** the API does not expose an article's language, so nothing could be filtered. It needs an API change (a `lang` on articles and a filter parameter): its own task. Until then the Settings page has only the interface language; no inert control.
- **Language of the summaries:** separate large task (DESIGN.md 9.1).
- **Weather widget:** in the plan, not in `DESIGN.md`, and against "fewer elements". Needs Javier's decision before it exists.
- **OPML import screen:** it needs the admin token, which must not live in a browser. The endpoint stays an administrator tool.
- **Lighthouse thresholds in CI** and **deployment** (Task 12): they need the production setup.
- **"How we got here"** (Phase 2): the layout leaves room for it; nothing is built.

## Acceptance

- `make frontend` (install, types, unit tests, build, end-to-end with axe) passes locally and in CI.
- Every claim shows source markers that link to an article of the story, or "no source".
- The app shows the cream palette and the grey palette according to the system, in English and in Spanish, with visible keyboard focus.
- No request leaves the page except to `${API_BASE}`.
