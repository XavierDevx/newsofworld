<p align="center"><img src="frontend/public/logo.svg" alt="NOW logo" width="220"></p>

> **Paused.** The project is not running; see [docs/RESUMING.md](docs/RESUMING.md).

# NOW: News of World

[![CI](https://github.com/XavierDevx/newsofworld/actions/workflows/ci.yml/badge.svg)](https://github.com/XavierDevx/newsofworld/actions/workflows/ci.yml)
[![License: PolyForm Noncommercial](https://img.shields.io/badge/code-PolyForm%20Noncommercial%201.0.0-blue)](LICENSE)
[![Docs: CC BY-NC-SA 4.0](https://img.shields.io/badge/docs%20%26%20data-CC%20BY--NC--SA%204.0-lightgrey)](LICENSE-DOCS.md)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](backend/pyproject.toml)
[![Status](https://img.shields.io/badge/status-phase%201%20in%20progress-orange)](#status-and-roadmap)

**A place to understand the context of the news, not just read it.**

NOW groups articles from many outlets and languages into *stories*, ranks them by how many **distinct** sources report them, and summarizes each story with an LLM where **every claim links to a real article**, or is shown as "no source". Each source carries a descriptive editorial profile (ownership, type, editorial line) with its provenance, and there is never a single left-right score.

The guiding idea: a piece of news is not only what happened today but **how we got here**. For each story NOW will show a bounded path of 3 to 5 real, linked antecedents, with an explicit "end of the road" instead of an infinite scroll.

> NOW is a **portfolio project, not a product**, aimed at data engineering, API integration and backend work, built in collaboration with AI. It is *source-available*, not open source: see [License](#license).

## About

Existing news tools each miss something. Google News ranks low-quality sources highly, Feedly has a good interface but charges for AI, Inoreader accumulates more feeds than anyone can read, and AMP pages get in the way. NOW is an attempt at the opposite: free AI to summarize and interpret, global reach without ideological bias but with the editorial stance of each source in plain view, and wire-agency copies counted once, as a single origin.

What the backend does today (Phase 1):

- **Ingests RSS/Atom** from a curated, versioned source registry, idempotently by canonical URL, with ETag / `If-Modified-Since`, retry with backoff, per-domain rate limits and per-source failure isolation.
- **Normalizes** articles: language detection, AMP and tracking-parameter stripping, wire-agency attribution (`(Reuters)`, `according to AFP`) and syndication fingerprints.
- **Clusters** articles into stories with multilingual embeddings (`paraphrase-multilingual-MiniLM-L12-v2`, local) and incremental clustering on pgvector.
- **Counts distinct sources**: twenty outlets republishing one wire story count as one source.
- **Scores trend** with a documented formula (distinct sources, velocity, recency, source quality).
- **Summarizes with cited claims** through an interchangeable LLM adapter (Gemini or DeepSeek). The model can only cite articles it was shown; anything uncited or citing something else is labelled "no source". Summaries are cached by content hash, and the LLM is only ever called by the worker.
- **Serves a read API**: a finite daily digest with an explicit end marker, story detail with source profiles, the source registry, OPML import and an on-demand reader mode.

## Architecture

```mermaid
flowchart LR
    R[(Source registry<br/>YAML)] --> W
    F[RSS / Atom feeds] -->|guarded fetch| W[Worker cycle]
    W --> N[Normalize] --> E[Embed] --> C[Cluster] --> T[Topic] --> S[Summarize<br/>cited, cached]
    W <--> DB[(PostgreSQL<br/>+ pgvector)]
    S -->|only the worker<br/>calls the LLM| L{{Gemini / DeepSeek}}
    DB --> A[FastAPI<br/>read API]
    A --> U[Digest · Story · Sources · Reader]
    A -.->|on demand,<br/>never stored| P[Publisher page]
```

- The **worker** (`python -m now.worker`) runs one full cycle and is separate from the **API**, which only reads. A PostgreSQL advisory lock allows one cycle at a time and is checked between stages.
- The **source registry** (`sources/sources.yaml`) holds each source's country, type, ownership, editorial line, quality and `access_policy`: `link_only` (default), `reader_transient` (reader mode on demand, never stored) or `reader_licensed` (verified open license).
- **Reader mode** extracts the article text on demand from the publisher's site, only for sources that allow it, honouring `robots.txt` (RFC 9309), and never stores or sends it to an LLM.

## Design principles

These are enforced by tests and reviewed in [`docs/reviews/`](docs/reviews/):

1. The repository contains **no third-party article text**: only metadata, short extracts (300 characters), cited summaries and links.
2. Every AI-generated claim cites a real article of the story, or is shown as unsupported. Nothing is invented.
3. A story counts **distinct** sources; republished wire copy counts once.
4. No single left-right score: editorial profiles are descriptive and carry provenance.
5. AI keys live only in the backend; what the reader reads is never sent to an LLM. The provider is swappable behind one interface.
6. Ingestion is idempotent and tested under concurrency.
7. Outbound fetching is hardened: an SSRF guard checks every redirect hop, response size and total time are bounded, and one bad feed or item never stops a cycle.

## Quick start

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker (for Postgres with pgvector).

```bash
docker compose up -d db                                   # PostgreSQL 16 + pgvector
docker compose exec db createdb -U now now_test           # database used by the tests (it is wiped on every run)
cd backend && uv venv .venv && uv pip install -e ".[dev,ml]" && cd ..
make check                                                # ruff, mypy, pytest, pip-audit, licenses
```

Run it (from `backend/`, with the virtualenv active):

```bash
alembic upgrade head                                      # create the schema
GEMINI_API_KEY=... python -m now.worker                   # one ingestion cycle, prints a JSON report
uvicorn now.api:create_app_from_env --factory             # read API on :8000
```

Configuration is read from the environment:

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy URL | `postgresql+psycopg://now:now@localhost:5432/now` |
| `NOW_TEST_DATABASE_URL` | database the test suite wipes (downgrade + truncate); its name must end in `_test`. `DATABASE_URL` is never used by the tests | `postgresql+psycopg://now:now@localhost:5432/now_test` |
| `NOW_SOURCES` | path to the source registry; set it when not running from a checkout with an editable install | `sources/sources.yaml` |
| `NOW_LLM_PROVIDER` | `gemini` or `deepseek` | `gemini` |
| `GEMINI_API_KEY` / `DEEPSEEK_API_KEY` | key for the chosen provider (backend only) | none |
| `NOW_LLM_MODEL` | model name. **Required for `gemini`** (Google retires models on a schedule, so there is no default); optional for `deepseek` | `deepseek-chat` |
| `NOW_EMBEDDER` | `minilm` (multilingual model, needs `.[ml]`) or `hash` (offline character trigrams, tests only, not cross-lingual) | `minilm` |
| `NOW_ADMIN_TOKEN` | bearer token for `POST /sources/opml` (at least 16 characters, shorter values stop the API at startup); unset disables the endpoint | none |
| `NOW_TRUSTED_PROXY_HOPS` | number of reverse proxies in front of the API; `X-Forwarded-For` is only trusted with a value above 0, so set it only if the API is reachable exclusively through that many proxies | `0` |
| `NOW_DOMAIN_INTERVAL_S` | minimum seconds between requests to one domain | `1.0` |
| `NOW_FETCH_WORKERS` | feeds fetched at the same time | `8` |
| `NOW_RETENTION` | days a story is kept by number of outlets, `outlets:days,...` | `1:8,2:30,3:90` |
| `NOW_PRUNE` | `report` counts what retention would delete, `delete` deletes it, `off` skips it | `report` |
| `NOW_ENRICH_LIMIT` | maximum stories summarized per cycle (0 or more) | `30` |
| `NOW_CYCLE_DEADLINE_S` | seconds after which the worker starts nothing new (at least 300; a lower value would stop clustering from ever running) | `2280` (38 min) |
| `NOW_EMBEDDER_REVISION` | commit hash that pins the embedding model on Hugging Face; empty means the head | none |
| `DATABASE_URL_UNPOOLED` | direct (not pooled) connection; preferred over `DATABASE_URL` when set, which the worker and the migrations need on Neon | none |

Front end (from `frontend/`, Node 22+; the API must be running on :8000):

```bash
npm ci
npm run dev                                               # http://localhost:5173, proxies /api to :8000
make frontend                                             # (from the root) typecheck, unit tests, build, Playwright + axe
```

The interface follows [`DESIGN.md`](DESIGN.md): a single reading column for reading and settings (lists and the story use the width of a wide screen: columns, and the sources beside the claims), a cream palette in light mode and greys in dark mode (they follow the system), English or Spanish interface (Settings). It only talks to the API (`VITE_API_BASE`, default `/api`); a test fails if a page request leaves for another host (service-worker traffic is covered separately: it never touches `/api`).

Deploying (Fly.io + Neon + Netlify + GitHub Actions): [`docs/deployment.md`](docs/deployment.md); how the pieces fit: [`docs/architecture.md`](docs/architecture.md).

## API

| Endpoint | Description |
|---|---|
| `GET /digest` | Today's stories (last 24 h, at most 20) ranked by trend, ending with `"end": true` |
| `GET /stories?section=chile` | Stories of the last 7 days (at most 50) ranked by trend. `section` is one of `world` (default; every story except sport), `chile`, `business`, `tech`, `health` (health and science: shown as "Health & Science", Task 22), `screen`, `sport`; anything else is a 422. `/digest` takes the same parameter. Both also take `sort`: `trend` (default) or `recent` (newest report first; Task 15). Every card carries `outlets` (first three), `outlet_count`, `countries` and `coverage` (the mini timeline marks) |
| `GET /stories/{id}?lang=es` | One story: primary article, all articles with editorial profiles, cited summary. `lang` is `en` (default) or `es`; the summary says which language it is really in (Spanish when the worker wrote it, English otherwise; Task 16) |
| `GET /sources` | Source registry (paginated); imported feeds expose only their host |
| `POST /sources/opml` | Import an OPML file (admin bearer token; 1 MB and 200 feeds max) |
| `GET /read?url=` | Reader mode for a stored article, only if its source allows it and the page is on one of its `reader_hosts`; `no-store`; at most 4 reads at once (`503` otherwise) |

Interactive docs are available at `/docs` when the API is running.

## Quality gates

`make check` runs, and CI repeats on every push:

- `ruff` lint and format, `mypy --strict`
- `pytest` (unit, API, an end-to-end data cycle from feed fixtures to a cited summary, and regression tests for every security finding)
- `pip-audit` (known vulnerabilities) and a dependency license gate
- `gitleaks` secret scanning on the full history

The pipeline was reviewed by an independent reviewer, with the findings, fixes and accepted limits recorded in [`docs/reviews/`](docs/reviews/).

## Repository layout

| Path | Contents |
|---|---|
| `backend/now/` | the application: `ingest`, `normalize`, `cluster`, `topics`, `trend`, `llm`, `enrich`, `worker`, `api`, `reader`, `opml`, `netguard` |
| `backend/tests/` | test suite with feed fixtures |
| `frontend/` | React + TypeScript + Vite PWA (`src/`), unit tests (Vitest) and end-to-end/accessibility tests (`tests/`, Playwright + axe) |
| `backend/alembic/` | database migrations |
| `sources/` | source registry and its schema |
| `backend/Dockerfile`, `fly.toml`, `netlify.toml`, `.github/workflows/worker.yml` | deployment: the API image, Fly config, the front-end host config, the scheduled worker |
| `docs/` | [design](docs/superpowers/specs/2026-12-07-now-design.md), [implementation plan](docs/superpowers/plans/2026-12-08-now-fase1-nucleo.md), reviews and task notes |
| `.claude/skills/` | development-strategy skill used while building the project |

## Status and roadmap

**Phase 1 (core)** is in progress: ingestion, normalization, stories, trend, cited summaries, digest and API are done and reviewed. The art direction (`DESIGN.md`) is approved and a minimal front end (digest, story with numbered citations, sources, reader mode, settings) is in place. The first real deployment has been run (API on Fly.io, database on Neon, worker in GitHub Actions, front end on Netlify); `docs/deployment.md` lists what it verified and what is still open. Still to do: the news-language filter and summaries in Spanish, and validating clustering quality against a hand-labelled set with the real multilingual model.

| Phase | Scope |
|---|---|
| 1. Core | ingestion, stories, trend, cited summaries, digest, API, basic front end, deployment |
| 2. Context | "How we got here" antecedent chains, topic graph and timeline |
| 3. Media | related YouTube videos and Bluesky/Mastodon posts |
| 4. Personalization | explainable ranking from local reading signals, metrics dashboard |

Known limits are documented rather than hidden: the DeepSeek adapter has only been tested against recorded responses (Gemini has run live), of the 82 curated feeds, 16 were fetched by the first worker run and 66 only from Javier's computer (none of those from the Actions runner yet, and some hosts may refuse GitHub's addresses), the topic of a story (Business, Technology, Health, Film & TV) is a nearest-description guess whose accuracy is unmeasured (so is the Chile contest that decides the Chile section), and cross-lingual clustering quality is unmeasured until the labelled evaluation set exists (see [`eval/README.md`](eval/README.md)). A citation proves that the cited article exists and was shown to the model, not that it supports the claim: the check is on existence, not on entailment. The worker exits with a non-zero code when a stage or the whole cycle fails, when every feed fails, or when more than half of the stories it tried to summarise failed; a feed that fails, or a few failed summaries, are listed in its report and are routine.

## License

The **code** is licensed under [PolyForm Noncommercial 1.0.0](LICENSE): you can use, study, modify and share it for any noncommercial purpose. It is **source-available, not open source** in the OSI sense. The **documentation and the source registry** are licensed under [CC BY-NC-SA 4.0](LICENSE-DOCS.md). This is not legal advice.

## Third-party notices

The bundled font and the front-end runtime libraries are listed, with their licences, in [`THIRD-PARTY.md`](THIRD-PARTY.md).

## Logo

The logo (`frontend/public/logo.svg`) was generated with an AI image tool (Recraft, free plan) from a prompt written for this project, then cleaned by hand (vector path simplified, transparent background, colour driven by the colour scheme). The tool's embedded AI-provenance metadata was removed in that cleanup; that removal and the AI origin are disclosed here. The same artwork is in `frontend/public/logo.svg`, `favicon.svg`, `icon-192.png`, `icon-512.png` and `frontend/src/assets/logoPath.ts`.

It is **not** covered by the PolyForm or CC licences above, and the project does **not** own it: under the free plan's terms the image belongs to the tool's provider, is public, and may be used for personal and non-commercial purposes only. That appears to fit a noncommercial portfolio project and no further (whether showing it in a job search counts as personal use is not something this repository can settle). Do not reuse the logo commercially, and replace it (a new generation under a paid plan, or a hand-drawn mark) before any commercial use of NOW. This is not legal advice.

## Third-party content

This repository does not contain the text of third-party articles. Articles, headlines and content that NOW links to belong to their authors. If you are responsible for a source and want it removed from the registry, please [open an issue](https://github.com/XavierDevx/newsofworld/issues).

## Contributing and security

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). To report a vulnerability, see [SECURITY.md](SECURITY.md).
