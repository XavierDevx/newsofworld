# NOW: News of World — Design

Date: 2026-12-07 · Status: approved on 2026-12-08 · Next step: implementation plan (not started when this was written)

> English translation of the original Spanish design document. Attributed quotes were originally in Spanish.

## 1. Intent

NOW is not just a news reader: it is **a place to understand the context** of what is happening in the world. The unit of the product is not the article but the **story** (a set of articles from many sources about the same event), together with its context: what happened, what had happened before, who is saying it and from which editorial line.

**Core principle (Javier, 2026-12-08):** a piece of news is not only what happened today but **how we got here**: it is a collection of earlier events and facts. For each story, NOW shows a bounded path of **3 to 5 antecedents** that explain how the topic came about. It is not an infinite loop: the path has a beginning and an end, and it is enough to understand.

It is a portfolio project (not a product) aimed at **data engineering, API usage and backend**, developed in collaboration with AI. It must be reviewable live and readable in the repository.

Why it exists (Javier's words): Google News prioritizes low-quality sources; Feedly has a good interface but paid AI; Inoreader accumulates sources that cannot all be consumed; the AMP format is disliked. The goal is free AI to summarize and interpret, global breadth without ideological bias but with an understanding of each source's editorial view, and priority for information coming from wire agencies.

## 2. Goals

- G1. Group articles from multiple sources and languages into **stories**.
- G2. Define "trending" in a measurable way that resists syndication (20 outlets republishing one wire story count as one source).
- G3. Prioritize the **primary news item** (first publication and/or attributed to an agency) and show analysis and other sources afterwards.
- G4. **Context per story** generated with free AI, with every claim linked to a source article.
- G5. **Topic graph** (entities, events, relations) to see antecedents.
- G6. **Descriptive editorial profile per source** (country, ownership/funding, type, editorial line in text), curated, with visible provenance.
- G7. A **finite** daily digest ("what matters today"), not infinite scroll.
- G8. Two-layer ranking: computed trend plus learned personalization, explainable ("why you see this") and with visible metrics.
- G9. Media: YouTube videos (channel RSS) and Bluesky/Mastodon posts related to the story.
- G10. Import OPML (e.g. from Inoreader) and score those sources alongside the global ones.
- G11. Clean reading (no AMP) of the full article.
- G12. Weather by geolocation (minor widget).
- G13. A fluid, modern interface, as a PWA.
- G14. **Consumption analytics**: record locally what the reader reads, discards and for how long (source, region, topic, editorial line) and show "your information diet"; that signal feeds the ranking. It is computed in the database, without sending personal data to any LLM.
- G15. **Interchangeable AI provider** (Gemini or DeepSeek) behind a common interface. The AI is limited to summarizing and extracting entities/relations for the graph; it does not need to be a powerful model.
- G16. **"How we got here"**: for each story, a chain of 3 to 5 antecedents (real, linked earlier news or events), ordered chronologically up to the current news, each with a line explaining its relation to the next (cause, precedent, reaction, escalation). This is the product's central feature.

## 3. Non-goals and anti-goals

Non-goals: user accounts, payments, native app, commercial use, X/Twitter (no free read access), paywalled content.

Anti-goals (a failure even if it "works"):
- A single left-right score for sources.
- Ranking that rewards clickbait or republication volume.
- AI context without a linked source (if there is no support, show "sin fuente", do not invent).
- Infinite scroll.
- Publicly and persistently republishing third-party full text.

## 4. Constraints

- Zero or near-zero cost: Gemini free tier, Open-Meteo (no key), RSS, GDELT, free hosting.
- Wire agencies do not offer usable direct RSS: Reuters shut theirs in 2020 and AP's stopped working in readers in 2024. So "agency first" is defined from data (see 6.2), not from a direct feed.
- Legal/copyright: full text is extracted **on demand by the reader, transiently and without storing it**; what is persisted is metadata, embeddings, cited summaries and links. This constraint weighs on the design of reader mode.
- AI use is bounded by quota: every LLM generation (Gemini or DeepSeek) happens in the worker (per story, cached by content hash), never per visit.

## 5. Approaches considered

- **A. Python + FastAPI + Postgres, ingestion worker separate from the API** (chosen). Covers backend, APIs and data with the stack he already masters; allows raw/clean/enriched layers, idempotency, CI and tests.
- B. Cloudflare Workers + D1 + Cron (TypeScript): cheap and always on, but looks more like a web app than data engineering and the article extractor is more limited.
- C. Warehouse style (DuckDB/Parquet + dbt-like models + API): strongest on data, but the product ends up in the background.

Chosen by Javier: **A**.

## 6. Design

### 6.1 Architecture

1. **Ingestion** (scheduled worker): reads the source registry and OPML; downloads RSS; stores the raw layer with ETag/If-Modified-Since, retries with backoff and per-domain rate limits. Idempotent by canonical URL (AMP and tracking parameters are removed).
2. **Normalization**: clean article (title, date, source, language, canonical URL, extract), detection of syndication and of agency attribution ("according to AFP", "(Reuters)", "AP").
3. **Grouping into stories**: multilingual embeddings plus incremental clustering; the story inherits the first-publication time and the primary article.
4. **Enrichment (interchangeable LLM, in the worker)**: story summary and context with citations to articles; entity and relation extraction. Cached by hash of the set of articles. A common adapter allows Gemini (free tier) or DeepSeek (very cheap) depending on configuration; only public news content is sent, never the user's reading data. Embeddings are computed with a local multilingual model in the worker (independent of the LLM provider).
5. **Graph**: entities, events and relations in Postgres (node and edge tables); GDELT as optional enrichment/historical backfill, not a dependency.
6. **Ranking**: layer 1 trend = f(independent sources, velocity, recency, source quality); layer 2 personalization = simple model (logistic regression or bandit) trained on clicks, discards and reading time; offline evaluation and a metrics dashboard.
7. **API** (FastAPI): stories, digest, graph, sources, weather, OPML import.
8. **Front end**: React + TypeScript (Vite), PWA.

### 6.2 Key data rules

- A story counts **independent** sources: articles that republish the same wire story collapse into one.
- "Primary news item": the earliest article of the cluster, preferring agency attribution or agency/public-media sources.
- Source registry (versioned YAML, 60–100 to start): country, language, type (agency, state, public, private, partisan, tabloid), ownership/funding, editorial line in text, quality, provenance of each label. Gemini may help draft; Javier reviews. Third-party ratings are not used because of license dependencies.
- Media: YouTube channel RSS and Bluesky/Mastodon feeds, associated with the story by entities and similarity.

### 6.2a How "How we got here" is built (designer's proposal)

1. **Candidates (no AI):** for the current story, look up earlier articles and events by shared entities, temporal proximity and embedding similarity, in the project's own database and in external archives.
2. **Selection (bounded AI):** the LLM receives only the retrieved candidates and picks 3–5 that form the chain, with one line per link and a relation type. **It cannot add anything that is not among the candidates**; every node points to a real article or event.
3. **Cap and end:** at most 5 nodes; the interface shows "end of the road". Going deeper is an explicit action by the reader, not an automatic scroll.
4. **Honesty:** causal relations are inferred by AI; they are shown labelled as such, with the source articles in view. If there are no sufficiently supported antecedents, fewer nodes or none are shown.
5. **Cold start:** at launch the project's own database has no history. Antecedents from weeks or months back depend on external archives (Guardian and NYT for archive, GDELT, and a Wikipedia-style events portal to be evaluated) and on an initial backfill; free news APIs only reach between 48 hours and one month of history.
6. **Evaluation:** a small set of hand-labelled stories (is the proposed chain reasonable?) and coverage metrics (percentage of stories with a supported chain).

### 6.2b News APIs to integrate (review of 2026-12-07)

Principle: **RSS is the backbone of freshness**; the free news APIs contribute archive, full text and global signal, not real time.

- Integrate: **Guardian Open Platform** (500 calls/day, full archive and text, free key; noncommercial use) and **NYT** (500/day) for historical context and primary analysis sources; **GDELT** (no key) for multilingual global signal and graph support.
- Optional: NewsData.io (200 credits/day, 12 h delay, 48 h of history) and GNews (100 requests/day, 12 h delay, noncommercial only): useful to discover coverage, not for "now".
- Discarded: NewsAPI.org (the free plan forbids staging and production, even internal).
- General limitation: most of these APIs return only a headline and a snippet; the full text is obtained on demand from the URL.
- Each integration sits behind a connector with the same interface, with quota and delay declared in configuration.

### 6.3 Screens (draft)

- **Today**: finite digest with the day's stories and a clear end.
- **Story**: primary news item on top; then analysis and other sources with their editorial profile; timeline and context graph; related videos and posts.
- **Sources**: registry with profiles and provenance; import OPML.
- **Reader mode**: clean text on demand, no AMP.
- Weather widget by geolocation (Open-Meteo).

## 7. Phases

1. Core: ingestion, normalization, stories, trend, cited summary, digest, API and basic front end, deployment, README with architecture.
2. Context graph and timeline.
3. Media (YouTube, Bluesky/Mastodon).
4. ML personalization and metrics dashboard.

## 8. Designer's calls (to validate)

- Hosting: Fly.io or Render + Postgres on Neon.
- Front end in React + Vite + TypeScript; PWA.
- Weather with Open-Meteo (no key).
- AI keys (Gemini or DeepSeek) live only in the backend; optionally the user may put their own in the browser for on-demand questions.
- Embeddings with a local multilingual model; the LLM only summarizes and extracts entities.
- Local consumption analytics and a "your information diet" panel (my idea, not literally requested).
- The name in the interface: "NOW" with the subtitle "News of World".
- Initial personalization with a local anonymous profile; it is documented as a limitation that with few users the model is a demonstration.

## 8b. Public repository, license, audit and source policy (2026-12-08)

**Purpose of the repo:** public portfolio, not a product. Other people can read it, learn and propose improvements; Javier maintains it over time. It must be protected against use to monetize his work.

- **License (confirmed by Javier on 2026-12-08):** code under PolyForm Noncommercial 1.0.0 (source-available, not OSI-approved; allows any noncommercial use, including personal, educational and nonprofit organizations). Documentation and source registry under CC BY-NC-SA 4.0. The README says "source-available", not "open source". Contributions under the DCO so the license can be enforced. A more permissive alternative: PolyForm Shield (only forbids competing products). This is not legal advice.
- **The repo contains no third-party article text**; only metadata, cited summaries and links.
- **Automated audit (CI gates):** Lighthouse (performance, accessibility, SEO), axe-core or pa11y (accessibility), Playwright (end-to-end tests and screenshots), secret scanning (gitleaks) before publishing and on every commit, dependency audit and license compatibility with the chosen one, linting and types. An AI-assisted code review as a complement, not a replacement.
- **Non-generic design:** the already available frontend design skill is used plus an "anti-generic" guide to be chosen; art direction defined before writing components (typography, color, reading density, motion).
- **Per-source access policy** in the registry (`access_policy`): `link_only` (link to the site only), `reader_transient` (on-demand reader mode, not stored) or `reader_licensed` (sources with an open license that allows republishing). Each site's robots.txt and terms are respected, and the README publishes a contact to remove a source. Source priority: agencies and public media, alternative and independent media, blogs and specialized publications; open licenses are verified one by one before enabling `reader_licensed`.

## 8c. Development strategy

Decided with the `elegir-estrategia-desarrollo` skill (see `.claude/skills/elegir-estrategia-desarrollo/references/casos.md`): hybrid. Light, spec-anchored SDD for contracts, data and legal policy; EDD (verification first) for the probabilistic parts, with a hand-labelled evaluation set as a precondition for "How we got here"; organic ODD as the daily working mode with a written criterion for a "large task" and a risk step done by someone other than the change's author; exploratory interface guided by `DESIGN.md`. First artifacts before product code: minimal contracts, evaluation set and `DESIGN.md`.

## 9. Pending for the builder

Choice of multilingual embedding model, exact incremental clustering algorithm, detailed table schema, repository structure, and the initial list of sources.
