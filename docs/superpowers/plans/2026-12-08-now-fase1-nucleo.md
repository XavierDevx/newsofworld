# NOW Phase 1 (core) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> English translation of the original Spanish plan. Literal strings that are test data for agency detection (for example `"según AFP"`) are kept in Spanish on purpose. The label for unsupported claims was originally `"sin fuente"` and was renamed to `"no source"` on 2026-12-09.

**Goal:** A NOW that works end to end: RSS ingestion, grouped stories, trend, summaries with verified citations, a finite digest, an API and a basic front end.

**Architecture:** Monorepo with `backend/` (Python, FastAPI, ingestion worker separate from the API, Postgres with pgvector) and `frontend/` (React + Vite + TS, PWA). The source registry is versioned YAML in `sources/`. The LLM sits behind an interchangeable adapter and is only invoked in the worker.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, httpx, feedparser, trafilatura, sentence-transformers (`paraphrase-multilingual-MiniLM-L12-v2`, local), pgvector, pytest, ruff, mypy; React, Vite, TypeScript, Playwright, axe-core, Lighthouse.

**Spec:** `docs/superpowers/specs/2026-12-07-now-design.md`. This plan covers only Phase 1 (section 7). "How we got here", the graph and the timeline (6.2a, Phase 2) will have their own plan, blocked by a hand-labelled set of antecedent chains. Media (Phase 3) and ML personalization (Phase 4) are also out of scope.

**Models (CLAUDE.md):** Sonnet orchestrates and executes; Haiku writes and runs the tests.

## Global Constraints

- The repo contains no third-party article text: only metadata, short extracts (max. 300 characters), cited summaries and links. Reader mode extracts on demand and **does not store**.
- Licenses: code PolyForm Noncommercial 1.0.0; docs and source registry CC BY-NC-SA 4.0. Dependencies with a compatible license (CI gate).
- AI keys only in the backend, through an environment variable. Nothing the user reads is sent to an LLM.
- Every claim in the summary cites an existing `article_id` of the story; without support, "no source" is shown.
- No single left-right score for sources. No infinite scroll.
- A story counts **independent** sources: what is republished from the same wire counts as one.
- Ingestion idempotent by canonical URL, tested with concurrency.
- Zero cost: Gemini free tier or DeepSeek, Open-Meteo without a key, Neon and Fly.io/Render on a free plan.
- The repository is written in English (originally: documentation in Spanish; code, identifiers and commits in English).

## Review Focus

1. A feed with malformed XML, odd encoding or items without a date: must not break the cycle; without a date, `fetched_at` is used. (Task 4)
2. A slow source, with 429 or down: does not block the others; backoff is applied and recorded. (Task 4)
3. The LLM cites a nonexistent id or invents a claim: the verifier marks it "no source" and it is not published as supported. (Task 7)
4. Reader mode requested for a `link_only` source or one blocked by robots.txt: refused and nothing is stored. (Task 8)
5. A day without stories, or articles in Japanese or Arabic: the digest shows its clear end and embeddings do not fail. (Tasks 5 and 8)

---

### Task 1: Repo skeleton and CI gates

**Files:**
- Create: `backend/pyproject.toml`, `backend/now/__init__.py`, `backend/tests/test_smoke.py`, `docker-compose.yml` (Postgres with pgvector), `.github/workflows/ci.yml`, `.gitignore`, `.gitleaks.toml`
- Modify: `README.md` (add a "Local development" section)

**Interfaces:**
- Produces: a single `make check` command (ruff, mypy, pytest, pip-audit, licenses) used by all tasks; local Postgres at `postgresql://now:now@localhost:5432/now`.

- [ ] **Step 1: Smoke test** `test_smoke.py::test_package_imports` with `import now; assert now.__name__ == "now"`.
- [ ] **Step 2:** `git init`, create `pyproject.toml` and a `Makefile` with `check`; run `make check`, expected PASS.
- [ ] **Step 3:** CI on GitHub Actions with the same gates plus gitleaks and Postgres as a service.
- [ ] **Step 4: Commit** `chore: scaffold backend and CI gates`.

### Task 2: Contracts: DB schema and source registry

**Files:**
- Create: `backend/now/models.py`, `backend/now/db.py`, `backend/alembic/versions/0001_initial.py`, `backend/now/registry.py`, `sources/sources.yaml` (15 initial sources), `sources/SCHEMA.md`
- Test: `backend/tests/test_registry.py`, `backend/tests/test_migrations.py`

**Interfaces:**
- Produces: `db.get_engine(url: str) -> Engine`; tables `sources(id, feed_url, access_policy, ...)`, `raw_items(id, source_id, guid, payload, fetched_at)`, `articles(id, source_id, canonical_url UNIQUE, title, published_at, lang, extract, agency, syndication_key, embedding vector(384), story_id)`, `stories(id, first_published_at, primary_article_id)`, `story_summaries(story_id, content_hash, summary_json, created_at)`. `registry.SourceEntry` (pydantic: `id, name, country, language, type, ownership, editorial_line, quality, provenance, access_policy, feed_url`) and `registry.load_registry(path: Path) -> list[SourceEntry]`. `access_policy` is `Literal["link_only","reader_transient","reader_licensed"]`; `type` is `Literal["agency","state","public","private","partisan","tabloid","independent","specialized"]`.

- [ ] **Step 1: Tests.** `test_registry_rejects_missing_provenance` (entry without `provenance` → `ValidationError`); `test_registry_rejects_unknown_access_policy`; `test_sources_yaml_loads` (the real YAML loads ≥ 15 entries with unique `id`s); `test_migration_upgrade_downgrade` (upgrade head and downgrade base without error).
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3:** Implement models, migration and `load_registry`. The 15 sources mix agencies or public media, independent media and specialized blogs; `reader_licensed` stays **forbidden** in the YAML until each license is verified (the validator rejects it if the `license_url` field is missing).
- [ ] **Step 4:** Run; expected PASS. **Step 5: Commit** `feat: schema and source registry contracts`.

### Task 3: URL canonicalization

**Files:**
- Create: `backend/now/urls.py`
- Test: `backend/tests/test_urls.py`

**Interfaces:**
- Produces: `canonicalize_url(url: str) -> str`.

- [ ] **Step 1: Tests** (`pytest.mark.parametrize`): `https://x.com/a/?utm_source=t&fbclid=1` → `https://x.com/a`; `https://x.com/amp/a` and `https://x.com/a/amp` and `https://amp.x.com/a` → `https://x.com/a`; `HTTP://X.com/a#frag` → `https://x.com/a`; non-tracking parameters (`?id=7`) are kept and sorted.
- [ ] **Step 2:** Run; expected FAIL. **Step 3:** Implement with `urllib.parse`; list of tracking parameters as a constant. **Step 4:** PASS. **Step 5: Commit** `feat: canonical url`.

### Task 4: Idempotent, resilient ingestion

**Files:**
- Create: `backend/now/ingest.py`
- Test: `backend/tests/test_ingest.py`, `backend/tests/fixtures/feeds/` (valid RSS, broken XML, no dates)

**Interfaces:**
- Consumes: `canonicalize_url`, `SourceEntry`, `get_engine`.
- Produces: `fetch_feed(source: SourceEntry, client: httpx.Client, state: FetchState | None) -> FetchResult` (with ETag and If-Modified-Since; `FetchResult.status in {"ok","not_modified","error"}`); `store_items(session: Session, source: SourceEntry, items: list[FeedItem]) -> int` (returns new rows).

- [ ] **Step 1: Tests.** `test_store_items_is_idempotent` (same feed twice → 0 new the second time); `test_concurrent_store_same_url_yields_one_row` (two threads with the same canonical URL → `count == 1`, no exception); `test_malformed_xml_returns_error_not_raise`; `test_item_without_date_uses_fetched_at`; `test_429_triggers_backoff_and_does_not_block_other_sources` (simulated client with `httpx.MockTransport`; the second source is processed); `test_not_modified_skips_parsing`.
- [ ] **Step 2:** Run; expected FAIL. **Step 3:** Implement with `INSERT ... ON CONFLICT (canonical_url) DO NOTHING`; exponential backoff with a cap and per-domain rate limit. **Step 4:** PASS. **Step 5: Commit** `feat: idempotent resilient ingestion`.

### Task 5: Normalization, agency and syndication

**Files:**
- Create: `backend/now/normalize.py`
- Test: `backend/tests/test_normalize.py`

**Interfaces:**
- Consumes: `FeedItem` (Task 4).
- Produces: `detect_agency(text: str) -> str | None`; `syndication_key(title: str, extract: str) -> str`; `normalize_item(item: FeedItem, source: SourceEntry) -> ArticleDraft` (`ArticleDraft`: `title, canonical_url, published_at, lang, extract, agency, syndication_key`).

- [ ] **Step 1: Tests.** `detect_agency("(Reuters) - Texto")` → `"Reuters"`; `"según AFP"` → `"AFP"`; `"texto sin agencia"` → `None`; `test_syndication_key_equal_for_same_cable_with_different_headline_casing_and_whitespace`; `test_extract_is_truncated_to_300_chars`; `test_japanese_and_arabic_titles_normalize_without_error`.
- [ ] **Step 2–4:** FAIL, implement (language with `langdetect` or the feed's), PASS. **Step 5: Commit** `feat: normalization and agency detection`.

### Task 6: Embeddings and clustering into stories (EDD)

**Precondition:** `eval/clustering_labeled.csv` (columns `article_id,story_label`) with at least 60 real articles labelled by hand by Javier. The first step generates the candidate CSV; **the label is set by Javier, not the agent**.

**Files:**
- Create: `backend/now/cluster.py`, `backend/scripts/export_candidates.py`, `eval/README.md`
- Test: `backend/tests/test_cluster.py`, `backend/tests/test_cluster_eval.py`

**Interfaces:**
- Consumes: tables `articles`, `stories`.
- Produces: `embed(texts: list[str]) -> np.ndarray` (shape `(n, 384)`, normalized); `assign_story(session: Session, article_id: int, threshold: float = 0.78, window_hours: int = 72) -> int` (returns `story_id`; creates the story if none exceeds the threshold); `pairwise_f1(pred: dict[int,int], gold: dict[int,int]) -> float`.

- [ ] **Step 1:** Export 100 candidate articles from a real ingestion cycle to CSV and ask Javier to label them. Stop until it exists.
- [ ] **Step 2: Tests.** `test_embed_shape_and_unit_norm` (includes Japanese and Arabic text); `test_same_event_two_languages_same_story` (an EN/ES pair from a fixture); `test_unrelated_articles_new_story`; `test_story_primary_is_earliest_article`; `test_cluster_eval_pairwise_f1_at_least_0_80` (marked `eval`, uses the CSV; initial threshold 0.80, tuned with Javier after seeing the first result).
- [ ] **Step 3–4:** FAIL, implement a centroid per story and assignment to the nearest within the window; tune `threshold` with the CSV, PASS. **Step 5: Commit** `feat: multilingual embeddings and incremental clustering`.

### Task 7: Trend and summary with verified citations

**Files:**
- Create: `backend/now/trend.py`, `backend/now/llm.py`, `backend/now/enrich.py`
- Test: `backend/tests/test_trend.py`, `backend/tests/test_llm.py`

**Interfaces:**
- Consumes: `articles`, `stories`.
- Produces: `independent_source_count(articles: list[ArticleRow]) -> int` (collapses by `syndication_key` and by `agency`); `trend_score(story: StoryStats, now: datetime) -> float`; `LLMProvider` (Protocol: `generate(prompt: str) -> str`) with `GeminiProvider` and `DeepSeekProvider`; `StorySummary` (`claims: list[Claim]`, `Claim(text: str, article_ids: list[int])`); `summarize_story(provider: LLMProvider, articles: list[ArticleRow]) -> StorySummary`; `verify_citations(summary: StorySummary, valid_ids: set[int]) -> list[Claim]` (returns the unsupported claims); `enrich_story(session, provider, story_id) -> None` (cached by `content_hash`, does not call the LLM if the hash did not change).

- [ ] **Step 1: Tests.** `test_twenty_outlets_same_wire_count_as_one_source`; `test_trend_score_grows_with_independent_sources_and_decays_with_age`; `test_verify_citations_flags_nonexistent_article_id`; `test_enrich_story_uses_cache_when_hash_unchanged` (a fake provider counts calls: 1, not 2); `test_unsupported_claim_is_rendered_as_no_source`; `test_provider_is_swappable_via_config` (same test with both adapters using simulated responses, no network).
- [ ] **Step 2–4:** FAIL, implement; the prompt includes only titles and extracts and asks for JSON with `article_ids` per claim; PASS. **Step 5: Commit** `feat: trend score and cited summaries`.

### Task 8: API, reader mode and OPML

**Files:**
- Create: `backend/now/api.py`, `backend/now/reader.py`, `backend/now/opml.py`
- Test: `backend/tests/test_api.py`, `backend/tests/test_reader.py`, `backend/tests/test_opml.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `GET /stories?section=` and `GET /digest` (finite: list plus `{"end": true}`), `GET /stories/{id}`, `GET /sources`, `POST /sources/opml`, `GET /read?url=`; `reader.fetch_reader(url: str, source: SourceEntry, client: httpx.Client) -> ReaderResult` which raises `ReaderRefused` if `access_policy == "link_only"` or robots.txt forbids it; `opml.parse_opml(xml: bytes) -> list[OpmlFeed]`.

- [ ] **Step 1: Tests.** `test_digest_empty_day_returns_end_marker`; `test_digest_has_at_most_20_stories_and_end_marker`; `test_read_refused_for_link_only_source` (HTTP 403, nothing inserted in the DB); `test_read_refused_when_robots_disallow`; `test_read_does_not_persist_text` (after the call, no table contains the body); `test_opml_import_creates_sources_and_skips_duplicates`; `test_story_detail_includes_source_profile_and_primary_article`.
- [ ] **Step 2–4:** FAIL, implement with `trafilatura` for extraction; PASS. **Step 5: Commit** `feat: api, reader mode and opml import`.

### Task 9: Worker, full cycle and end-to-end data test

**Files:**
- Create: `backend/now/worker.py`, `backend/now/config.py`
- Test: `backend/tests/test_worker_e2e.py`

**Interfaces:**
- Produces: `run_cycle(settings: Settings, client: httpx.Client, provider: LLMProvider) -> CycleReport` (`CycleReport`: `fetched, new_articles, new_stories, enriched, errors`); `python -m now.worker` runs one cycle.

- [ ] **Step 1: Test.** `test_cycle_from_feed_fixtures_to_enriched_story`: three feed fixtures (two with the same wire, one in another language) → `new_stories == 1`, `independent_source_count == 2`, summary with valid citations, an identical second cycle → `new_articles == 0`.
- [ ] **Step 2–4:** FAIL, implement, PASS. **Step 5: Commit** `feat: worker cycle`.
- [ ] **Step 6 (risk step, a person or agent other than the author):** review Tasks 4 to 9 looking for race conditions, paths that store third-party text and key leaks; record findings in `docs/reviews/phase1-risk-review.md`.

### Task 10: Art direction (`DESIGN.md`)

**Files:**
- Create: `DESIGN.md`

- [ ] **Step 1:** With the `frontend-design` skill (and taste-skill or anti-slop if Javier has already installed them), propose 2 directions (typography, color, reading density, motion, treatment of "end of the road") with concrete examples for the Today and Story screens.
- [ ] **Step 2:** Javier chooses and approves. **Stop; do not write components without an approved `DESIGN.md`.**

### Task 11: Basic front end (PWA)

**Files:**
- Create: `frontend/` (Vite + React + TS), `frontend/src/pages/{Today,Story,Sources,Reader}.tsx`, `frontend/src/api.ts`, `frontend/src/WeatherWidget.tsx`, `frontend/tests/e2e.spec.ts`
- Modify: `.github/workflows/ci.yml` (Playwright, axe, Lighthouse)

**Interfaces:**
- Consumes: Task 8 endpoints and Open-Meteo (`https://api.open-meteo.com/v1/forecast`, no key).
- Produces: screens Today (digest with a clear end), Story (primary on top, other sources with editorial profile, summary with linked citations, "no source" visible), Sources (profiles, import OPML), Reader mode, weather widget.

- [ ] **Step 1: Playwright tests.** `today shows end-of-digest marker`; `story page links every claim to a source article`; `reader page shows refusal message for link_only source and offers the original link`; `weather widget falls back to a "no location" state when geolocation is denied`; axe with no critical violations on the 4 screens; Lighthouse accessibility ≥ 0.95 and performance ≥ 0.85 (initial values, tuned with Javier).
- [ ] **Step 2–4:** FAIL, implement following `DESIGN.md`, PASS. **Step 5: Commit** `feat: basic pwa frontend`.

### Task 12: Deployment and architecture README

**Files:**
- Create: `docs/architecture.md`, `fly.toml` (or `render.yaml`), `docs/deployment.md`
- Modify: `README.md` (status, diagram, "source-available" notice, contact for removing sources)

- [ ] **Step 1:** Confirm Fly.io or Render with Javier and create the database on Neon; **the accounts and keys are created by him**, not the agent.
- [ ] **Step 2:** Deploy the API and the scheduled worker; verify `GET /digest` in production. **Step 3:** Run gitleaks over the whole history before making the repo public. **Step 4: Commit** `docs: architecture and deployment`.

---

## Self-review

- **Spec coverage (Phase 1):** ingestion (T4), normalization and agency (T5), stories (T6), trend and cited summary (T7), digest and API (T8), OPML (T8), reader mode (T8), weather (T11), basic front end (T11), deployment and README (T12), contracts and CI (T1, T2), `DESIGN.md` (T10), licenses and audit (T1, T11). Out of this plan on purpose: 6.2a, graph, GDELT, Guardian and NYT, media, ML, consumption analytics (G14).
- **Size of the source list:** the spec asks for 60 to 100; this plan starts with 15 and the expansion is Javier's curation work, with license verification.
- **Consistent types:** `SourceEntry`, `FeedItem`, `ArticleDraft`, `StorySummary` and `verify_citations` are used with the same signatures where they are consumed.
