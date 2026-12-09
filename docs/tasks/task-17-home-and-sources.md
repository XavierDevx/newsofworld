# Task 17: a loading screen, a Home instead of the Sources tab, and more sources

## Javier's literal request (2026-12-09)

> "Se despliega ahora por hora. Me gustaría que tuviese una pantalla de carga. Eliminar la pestaña de fuentes.y reemplazar por un home que tenga un manifiesto por la información global, con un resumen de las fuentes (o un carrusel con logos en png). Me gustaría que revisaras más páginas como Omicrono, El Androide Libre, Motorpasión, Pisapapeles, Applesfera, Sensacine, Vandal, Fotech, Culto de La Tercera, Genbeta, TVLine, Chocale, Ole, Nintenderos, Hipertextual. Junto con más fuentes en inglés para complementar."

## Why this is a large task

A new route and a change of the header (DESIGN.md), and a change to the source registry (new outlets).

## Decisions (mine, to be confirmed by Javier)

1. **Home.** `/` becomes the Home; the list is `/digest`. The header is Home, Digest, Settings (the Sources tab is gone). Old links keep working: `/?s=…`/`/?v=…` and `/stories` redirect to `/digest`. **The Sources page is not deleted**: it is where the editorial profile of every outlet lives (owner, self-description, where each label comes from), which the product promises, and the story page links every outlet name to it. It stays at `/sources`, reached from the Home ("All sources and their profiles") and from the story page, just not from the header.
2. **Manifesto** (DESIGN.md 5.14): five short paragraphs that say only what the product does today (independent sources counted once, every claim linked or marked "no source", no left-right score, links and not copies, the order and origin of the coverage). It does not promise the "how we got here" chains: they are Phase 2 and do not exist.
3. **Summary of the sources**: counts from the registry (outlets, countries, languages) and the countries with their number of outlets, from `/sources`, so it is never out of date with the registry. **No logos.** Javier offered "or a carousel with logos in PNG"; I chose the summary because the outlets' logos are their trademarks and artwork, the repository is public and holds no third-party material (an invariant), and I cannot check any licence for them. If he wants logos anyway, the way is that he supplies or approves the files; the Home has room for a row of them.
4. **Loading screen**: a static splash in `index.html` (the line and the dot of the logo drawing themselves) that is on screen from the first byte until the app replaces it, and the same animation in place of the plain "Loading…" line while a page waits for the API (the API on Fly can take seconds to wake). No script and no inline style (the CSP forbids them); it respects `prefers-reduced-motion`.
5. **More sources**: his fifteen outlets plus about thirty English ones. I cannot reach the outlets from here and a web search did not confirm the feed addresses, so they are in `backend/scripts/candidates_task17.txt` **unverified**. Javier runs `check_feeds.sh` on them from his computer (the same procedure as Tasks 13 and 14) and only the ones that answer `200 https feed` enter `sources/sources.yaml`. **Fotech** could not be identified (no site of that name found): needs its address. **Olé** is already in the registry.

## Built

Frontend only (no API change): `HomePage` (`/`), `/digest` for the list, `Loading`/`LoadingMark`, the splash in `index.html`, `summarizeSources`/`countryName` in `lib.ts`, header Home / Digest / Settings. Tests: 43 unit, 80 end to end (including axe on the Home and on the loading screens, the splash with the bundle held back, reduced motion, the old addresses, a failing `/sources`); mutation-checked (redirect, the animation, the splash). Found by looking at screenshots and fixed: the manifesto was hyphenated mid-word on a phone, and the country list stuck to the sentence above it. Backend: nothing yet; the sources wait for Javier's feed check (`backend/scripts/candidates_task17.txt`).

## Sources, after Javier's check (2026-12-09)

35 feeds entered the registry (127 in all: 67 English, 53 Spanish, 7 Portuguese; 14 Chilean). Profiles are agent drafts, ownership "to be verified" where unsure, quality `medium` except The Guardian (Culture), which copies The Guardian (World). Left out: Omicrono (404), El Androide Libre (200, not a feed), VentureBeat (429), Kotaku (403), CBC World (curl failed), The Hindu (404). Accepted limits: Culto and The Guardian (Culture) share a newsroom with La Tercera and The Guardian (World), and several Webedia, Future and Penske brands may share material, so they can count as separate origins; ScienceDaily largely republishes press releases that other outlets also carry; Pisapapeles is `INT` because its country is unknown; the profiles were not reviewed by anyone but the agent that wrote them.

## Gemini usage (Javier's screenshot, 2026-12-09, free tier, Gemini 3.5 Flash Lite)

One day: 64 requests, 23,659 input and 10,312 output tokens, two bursts of 30 requests (two worker cycles), one transient 503 and a 100 % success rate otherwise. About 370 input and 160 output tokens per request. That is tiny: no cost today and no sign that a cheaper model is needed. What would hit a limit first is the number of requests per day, not tokens (see the "Límite de frecuencia" page); an hourly worker would be up to about 24 cycles of at most 30 requests.

## Not decided / open

- "Se despliega ahora por hora": the worker cron was every three hours; Javier answered "Si, cada hora" and `.github/workflows/worker.yml` now runs at minute 17 of every hour (committed straight to `main`, a one-line change). Margin against the Gemini limits: at most `NOW_ENRICH_LIMIT` (30) requests per cycle, so at most 720 a day; only stories in the top 30 by article count whose articles or prompt changed cost a request, so the steady state is far below that.
- Where Spanish video-game and gadget sites (Vandal, Nintenderos, Applesfera) land in the section filter: the topic classes are business, tech, health, screen and sport, so games probably fall in Technology or in no section. Not changed.
