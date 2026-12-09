# Task 15: richer list rows, one news page, and the section row on a phone

## Javier's literal request (2026-12-09)

> "Las filas de las listas no muestran qué medios la cubren ni la sección. Trabajar y dame ideas de ello"
> "Digest y Stories son casi la misma página (24 h top 20 frente a 7 días top 50). - Fusionar en una página filtrando la información por inmediatez o reelevancia."
> "La fila de secciones ocupa dos líneas en teléfono. - en movil puede funcionar como carrusel o tener un botón de hamburguesa con un menu lateral, busca tendencias de diseño actual"

(The fourth point, the language of the summaries, is Task 16.)

His answers to the choices I put to him (2026-12-09):

| Question | Answer |
|---|---|
| Section row on a phone | **A scrollable row with the next chip peeking** (recommended). Research: hidden navigation is discovered about 20 % less and is about 15 % slower on mobile (NN/g); a visible scrollable row suits browsing news sections if it shows there is more |
| Merging Digest and Stories | **One selector with 3 modes**: Today (24 h by coverage), Latest (24 h newest first), Week (7 days by coverage) |
| What a row adds | **All four**: the outlets, the section, the countries, a mini coverage bar |

## Why this is a large task

New fields in the public API (`outlets`, `countries`, `coverage` on every story card; a `sort` parameter on `/digest` and `/stories`) and a change to the interface contract (DESIGN.md 5.1, 5.8, header).

## Decisions (mine, to be confirmed by Javier)

1. **Card fields** (additive; an old front end ignores them): `outlets` (the first three outlets in order of first article, each with id and name), `outlet_count`, `countries` (ISO codes of the distinct source countries, most articles first; `INT` and unknown are left out), `coverage` (the dated articles as `{at: 0-100, wire: bool}` on the story's own time axis, at most 24; null when there are fewer than two outlets or no span, the rule of DESIGN.md 5.12). They come from the articles `ranked()` already loads, so no extra query.
2. **`sort`** on `/digest` and `/stories`: `trend` (default, today's order) or `recent` (newest article first). Anything else is 422.
3. **One page.** The front end uses three views of the list: `today` = `/digest`, `latest` = `/digest?sort=recent`, `week` = `/stories`. The address keeps `?v=latest` / `?v=week` (today has none) next to `?s=` for the section. `/stories` redirects to `/?v=week`. The header becomes News, Sources, Settings (Noticias, Fuentes, Ajustes). The end marker stays on every view: the lists are finite.
4. **Row** (DESIGN.md 5.1): title, extract, a line with the outlets ("La Tercera, BBC, ADN and 4 more"), the existing meta line extended with the section (only when the page is not already that section) and the countries ("4 countries"), and the mini coverage bar (decoration, `aria-hidden`: the text says the same). No badge: the section is words in the meta line.
5. **Section row on a phone** (up to 36 rem): a single scrollable line, scroll-snap, bleeding to the screen edge so the next chip is cut off, the current section scrolled into view. From 36 rem it wraps as before (everything visible).

## Built

Backend: `ranked()`/`card()` add `outlets`, `outlet_count`, `countries`, `coverage`; `sort=recent` on `/digest` and `/stories` (tests in `backend/tests/test_api.py`, five mutations checked: sort, `INT`, outlet cap, same-instant and single-outlet rules). Frontend: `ViewSwitch`, `MiniCoverage`, the row of DESIGN.md 5.1, `StoriesRedirect`, the scrolling `SectionFilter` (DESIGN.md 5.8, 5.13). Checked with screenshots at 390 and 1280 px in both palettes (found and fixed: "3 países" broke across lines on a phone, now a non-breaking space) and with end-to-end tests including axe on `/?v=latest`, `/?v=week` and `/stories`. Two tests that raced the network (an assertion made before the request had been sent; a second `status` region while the list was loading) and one that raced focus (a Tab before the page had settled) were made deterministic; they were already racy before this task.

## Not verified (accepted limits)

- The scroll affordance (a cut-off chip) is tested in a headless browser, not on a real phone.
- `coverage` and `outlets` are as good as the clustering: a story that should have merged is still two rows.
- The countries line counts the registry's `country`, which is the outlet's home, not where the event happened.

## Out of scope

The language of the summaries (Task 16), a language filter, search.
