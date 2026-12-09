# Handoff (historical, written 2026-12-08; status updated 2026-12-09)

> This note was written when Tasks 1 to 7 were done. Tasks 8 and 9 and the risk-review fixes have since been completed; see `CLAUDE.md` for the current status and `docs/reviews/phase1-ledger.md` for per-task decisions.

State then: **Tasks 1 to 7 of the plan finished** on branch `fase-1-nucleo`. Remaining: **Task 10** onwards.

Plan: `docs/superpowers/plans/2026-12-08-now-fase1-nucleo.md`. Design: `docs/superpowers/specs/2026-12-07-now-design.md`. Per-task decision log (rulings): `docs/reviews/phase1-ledger.md`. Read it before continuing: the real signatures differ a little from the plan and are noted there.

## How to resume

```bash
git checkout fase-1-nucleo
docker compose up -d db                       # Postgres with pgvector (a local Postgres 16 was used in the sandbox)
cd backend && uv venv .venv && uv pip install -e ".[dev,ml]" && cd ..
make check
```

Tests that could not be run in the sandbox (it cannot reach Hugging Face): `pytest -m ml` (real multilingual model) and `pytest -m eval` (needs `eval/clustering_labeled.csv`).

## Working mode (decided by Javier)

- Native execution: Sonnet implements everything in one session; Haiku for tests; **the final review of the whole branch is done by Opus**.
- Strict TDD (failing test, then code), one commit per task, ledger updated.
- Do not build plans or solutions that were not asked for: ask.

## Pending

1. **Task 6, missing part (needs Javier):** label at least 60 articles (`backend/scripts/export_candidates.py`, `eval/README.md`), tune the 0.78 threshold and run `pytest -m ml` and `pytest -m eval` with the real model. `SentenceTransformerEmbedder` is written but **has never been run**.
2. ~~**Task 10** `DESIGN.md`~~ **approved 2026-12-09.** Left over: the logo (SVG wordmark, constraints in DESIGN.md section 10); the language of summaries (done in Task 16: both languages in one call, chosen in Settings). Design skills: `docs/SETUP-SKILLS.md`.
3. **Task 11 (front end) is done and merged; Task 12:** Lighthouse CI, deployment (Fly.io or Render + Neon; Javier creates the accounts).

## Not verified (treat as risk)

- Gemini and DeepSeek adapters: only tested with simulated responses; endpoints, default model of DeepSeek (`deepseek-chat`; Gemini has no default, `NOW_LLM_MODEL` is required) and formats not checked with real calls.
- 127 sources in `sources/sources.yaml` (67 English, 53 Spanish, 7 Portuguese; 14 Chilean, `country: CL`; 35 of them added in Task 17, all `200 feed` when Javier checked them; left out: Omicrono 404, El Androide Libre not a feed, VentureBeat 429, Kotaku 403, CBC World curl failed, The Hindu 404, Fotech unidentified; Pisapapeles has no known country and is `INT`; Argentina, Brazil, Mexico, Colombia, Spain and a dozen world outlets): the first 16 were checked only by the worker (15 of 16 answered in the first Actions run, 2026-12-09; `un-news` got an HTTP 404 from the runner although it answers 200 to a laptop with the worker's own headers, cause open: likely the runner's address range); the 66 added in Task 13 and the 10 sports feeds of Task 14 answered HTTP 200 with a feed when Javier checked them from his computer (`backend/scripts/check_feeds.sh`), and the runner has not seen them yet. All `link_only`; their profiles are agent drafts written from general knowledge, pending Javier's review (quality `medium` by default, ownership marked "to be verified" where unsure). Cooperativa and Diario Financiero failed the first check and are in the registry from the second batch, with URLs that answered the second one. Sports candidates that failed his check: Sport (HTTP 406), TyC Sports and Mediotiempo (404), Redgol (not a feed); ESPN soccer and ESPN Deportes answered but are left out (a sub-feed of ESPN's own and a Spanish edition of an outlet already listed). Other candidates that failed Javier's check and are not in the registry: BioBioChile, El Mostrador, Emol, T13, 24 Horas, Estrategia, CHV Noticias, El Desconcierto, Página/12, Brasil de Fato, The Brazilian Report, El Universal, Milenio, Proceso, Animal Político, Excélsior, Portafolio, Público, RTVE, EFE, Americas Quarterly, CNN en Español, DW Español; CNN International answered but its feed is `http://` and the registry only accepts `https://` (a test enforces it), so it is out until an `https://` URL is checked. A second-language edition of an outlet already listed (BBC Mundo, France 24 en español, UN News en español, Buenos Aires Times) was left out on purpose: its translation has different text and would count as an independent origin. Portuguese is a new language for the project (DESIGN.md 9.1 lists English and Spanish): the articles cluster with the others, but there is no language filter and the summaries are written in English and Spanish (Task 16; Portuguese news is summarised in those two).
- The CI license gate only fails on AGPL; tighten it with an allow-list.
