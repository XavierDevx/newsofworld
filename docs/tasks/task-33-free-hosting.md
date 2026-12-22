# Task 33: free hosting and a cheaper architecture (design only)

Javier, 2026-12-20:

> "Quiero migrar a opciones gratuitas, optimiza la aplicación revisando la arquitectura."

Later the same day (translated by the coordinator): "Maybe a good point is that the system only looks for news that repeat (multi-outlet), generates the AI analyses, and perhaps removes some sections that bring no news. What I need most is CONTEXT, not simple information, considering there are more phases ahead including graphs, Bluesky integration and others."

Constraint: **$0, no card, no surprise billing.** Nothing here is implemented. Large task by `CLAUDE.md` (schema, public API, more than one module): code waits for Javier's answers to section 8.

## 1. Facts this design rests on

| Fact | Value | Source |
|---|---|---|
| Neon period of project `royal-night-50608459` | 2026-12-09 to **2027-01-01 00:00 UTC**; transfer resets then | `describe_project`, read 2026-12-20 03:15 UTC |
| Transfer used | 5.379 GB of 5 GB | same |
| Transfer rate since the fixes | 4.923 GB (12 Dec 19:10) to 5.379 GB (20 Dec 03:15): **62 MB/day, about 1.9 GB per month** (worker about 24 MB/day, the rest API and checks) | handoff + `describe_project` |
| Neon storage cap | **1 GB per project** (`branch_logical_size_limit` 1024 MB), 20 GB per account | `describe_project`; [Neon plans](https://neon.com/docs/introduction/plans) |
| Neon projects | 100 per Free account, **5 GB transfer per project per month, no account total** ("10 Free projects can each use 5 GB in the same month") | [Neon plans](https://neon.com/docs/introduction/plans) |
| Neon over the limit | compute suspended, SQLSTATE 53000 / HTTP 402, until the period ends; data never deleted; the Launch round trip needs a payment method (out) | same |
| Neon compute | 100 CU-h per project per month; used ~14 CU-h in 11 days | same; `compute_time_seconds` 51 877 |
| DB size | 408 MB, growing ~18 MB/day, retention deletion off | brief |

**Consequence:** at today's growth the database reaches Neon's 1 GB in about 33 days (late January), whichever host serves it. Turning retention on and slimming storage (section 3) is needed in **every** design.

The "site shows no news" cause was not verified here (Neon still answers; Fly may be the one refusing). Not needed for the decision.

## 2. Free tiers checked (late 2026)

Fetched where possible; neon.com and supabase.com could not be opened from the sandbox, so some rows come from search results only (marked *s*).

### Database

| Host | Storage | Transfer | Idle behaviour | Card | Vectors | Notes |
|---|---|---|---|---|---|---|
| **Neon Free** (same account) | 1 GB/project | 5 GB/project/month | scales to zero after 5 min | no | pgvector | a new project in the same account is allowed by the plan: no second-account risk ([plans](https://neon.com/docs/introduction/plans)) |
| Supabase Free *s* | 0.5 GB | 5 GB + 5 GB cached | **paused after 1 week without enough database activity**; restore by hand | no | pgvector | 2 active projects ([pricing](https://supabase.com/pricing), [pausing](https://supabase.com/docs/guides/platform/free-project-pausing)) |
| Aiven Free *s* | 1 GB, 1 node | not stated | "unused instances will be stopped" | no | pgvector | one free service per type ([free plan](https://aiven.io/free-postgresql-database), [pgvector](https://aiven.io/blog/aiven-for-postgres-supports-pgvector)) |
| CockroachDB Basic *s* | 10 GiB | 50 M request units | none | unclear | own VECTOR type, not pgvector | overage is **billed** with a card; Postgres dialect differs ([pricing](https://www.cockroachlabs.com/docs/cockroachcloud/learn-about-pricing)) |
| Turso Free *s* | 5 GB | 500 M rows read, 10 M written | archived after 10 days idle | no | libSQL vectors, not pgvector | queries fail when over ([pricing](https://turso.tech/pricing)); full rewrite off Postgres |
| Xata *s* | unclear | | | | | free SaaS tier reported retired in 2026; not verified ([blog](https://xata.io/blog/changes-free-tier)) |
| Cloudflare D1 Free *s* | 500 MB/DB, 5 GB account | 5 M rows read, 100 k written per day | none | no | none | since 2026-09-01 queries fail when over, no billing ([limits](https://developers.cloudflare.com/d1/platform/limits), [change](https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/)) |

### API and static hosting

| Host | Free allowance | Card | Gotcha |
|---|---|---|---|
| Fly.io *s* | none for new accounts (trial, then pay as you go); legacy plans keep allowances | **yes** | [free trial](https://fly.io/docs/about/free-trial/), [cards](https://fly.io/docs/about/credit-cards/) |
| Render Free *s* | 750 instance h/month | disputed (Render says no) | spins down after 15 min, **wakes in up to a minute** ([docs](https://render.com/docs/free)) |
| Koyeb *s* | 1 small instance | **yes** ($1 hold, per its FAQ) | [FAQ](https://www.koyeb.com/docs/faqs/pricing) |
| Railway | trial only | | not free |
| Google Cloud Run *s* | 240 k vCPU-s/month | billing account (card) | [pricing](https://cloud.google.com/run/pricing) |
| Oracle Always Free *s* | VMs | **yes**, one account per person | [FAQ](https://www.oracle.com/cloud/free/faq/) |
| Hugging Face Spaces *s* | CPU basic 2 vCPU 16 GB, disk not persistent | no | sleeps after 48 h; users report free CPU being restricted ([docs](https://huggingface.co/docs/hub/en/spaces-overview)) |
| **Cloudflare Workers Free** *s* | 100 k requests/day, 10 ms CPU each | believed no (not verified) | over the limit: error 1027, no billing ([limits](https://developers.cloudflare.com/workers/platform/limits)) |
| Cloudflare Pages Free *s* | unlimited static bandwidth, 500 builds/month, 20 000 files | no | whether direct uploads count as builds: not verified ([limits](https://developers.cloudflare.com/pages/platform/limits)) |
| **Netlify** (credit plans) *s* | 300 credits/month; **production deploy 15 credits, bandwidth 20 credits/GB** | no | about 20 deploys a month at most; legacy accounts differ ([credits](https://docs.netlify.com/manage/billing/billing-for-credit-based-plans/credit-based-pricing-plans/)) |

### Worker

| Host | Allowance | Gotcha |
|---|---|---|
| **GitHub Actions**, public repo | standard runners free, no minute cap ([billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)); cache 10 GB per repo ([limits](https://docs.github.com/en/actions/reference/limits)) | the terms forbid uses "unrelated to the production, testing, deployment, or publication of the software project" ([terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features)). Building and publishing the site's data is defensible as "publication", but it is a grey zone **already today**. |

**Second accounts:** not needed anywhere. Neon allows 100 projects per Free account, each with its own transfer. Oracle explicitly allows one account per person. Neon's and Supabase's terms on duplicate accounts were not read.

**Not verified:** whether Render and Cloudflare (Workers, R2) ask for a card at signup; whether Netlify caches proxied `/api` responses; whether Javier's Netlify account is on credits or legacy; Netlify's proxy timeout against a one-minute Render wake.

## 3. Where the bytes go, and what can go

### Transfer (Neon counts only what leaves it)

| Path | Today | Lever |
|---|---|---|
| Worker ↔ Neon | ~1.4 MB a cycle, 17 cycles a day: **~0.74 GB/month** | fine; the candidate pre-filter (Task 29/30) is the main cost |
| API ↔ Neon | ~1 MB per uncached list, 28 lists (7 sections × 2 sorts × 2 windows), cache 1 h, lost when Fly stops: **~1.1 GB/month** (remainder of the 62 MB/day) and grows with visitors | **static snapshots**: the public site reads no database |
| Browser ↔ Netlify | 772 kB of shell (cached by the service worker) plus JSON | Cloudflare static if the Netlify account is on credits |

### Storage (estimates; *guess* = not measured)

Row sizes from the brief: article ≈ 2.66 kB (233 MB / 87.5 k), story ≈ 1.94 kB (122 MB / 63 k). A 384-float `vector` is 1 544 B; a `halfvec` 776 B.

| Lever | Saves | Cost or risk |
|---|---|---|
| **Retention on** (`NOW_PRUNE=delete`, 8/30/90) | stops the 18 MB/day growth | irreversible; needs the independent review `CLAUDE.md` asks for |
| **Drop article embeddings after 4 days** (clustering window 72 h + margin) | ~1.5 kB per article, **~55 % of the articles table** | they are recomputable from title + extract with the same model (deterministic), so nothing is lost for good |
| **Centroids as `halfvec`**, and none on single-outlet stories older than 4 days | ~0.8 to 1.5 kB per story | half precision changes cosine by ~1e-3 (*guess*, test against the 0.78 threshold) |
| **`raw_items` kept 2 days** instead of 8 | ~40 of 53 MB | written, never read (only retention and purge touch it); its rows play no part in idempotency (that is `articles.canonical_url` unique) |
| Binary-quantised vectors | more | breaks the threshold semantics; not worth it at this size |
| SQLite / sqlite-vec | — | rewrite of SQLAlchemy, JSONB, pgvector, Alembic and the concurrency tests; only worth it in a no-server design |

Steady state with retention 8/30/90 (*guess*: 6 k articles/day, half in single-outlet stories, the other half split evenly between 2 and 3+ outlets):

| | Articles kept | Stories kept | Size as today | Size slimmed |
|---|---|---|---|---|
| 1 outlet, 8 days | 24 k | 32 k | | |
| 2 outlets, 30 days | 45 k | 33 k | | |
| 3+ outlets, 90 days | 135 k | 54 k | | |
| **Total** | **204 k** | **119 k** | **~830 MB + indexes: too close to 1 GB** | **~380 MB** |

### "Keep only what repeats" (Javier's lever)

| Question | Answer |
|---|---|
| Clustering needs recent singletons | Yes, as attach targets, but only inside the ±72 h window: after it no new article can join them. A single-outlet story can be held **pending 4 days** with its centroid, then dropped if no second outlet came. A late item (published up to 8 days back, still accepted by ingestion) that would have joined a deleted singleton becomes a new singleton: a small effect. |
| Does it lose re-ingestion safety | No. Tombstones (Task 27, 30 days) stop a deleted URL from coming back. The rule that the first keep time is at least 8 days (`retention.parse_rules`) would have to go: a data-deletion change that needs an independent review. |
| Savings **today** | Single-article stories ≈ 44 k × 1.94 kB ≈ **85 MB** of stories, and about half the articles ≈ **117 MB** (*guess*: same row size): **~200 of 408 MB**. |
| Savings **in steady state** | Keeping singletons 4 days instead of 8 saves ~12 k articles and ~16 k stories, **~60 MB as today, ~25 MB slimmed**. The bulk is the 30/90-day multi-outlet stories; embeddings matter more than singletons. |
| Transfer | Smaller candidate window for clustering and shorter lists if lists show only ≥2 outlets: a few hundred kB a cycle (*guess*). |
| What it changes for readers | "Latest" and **Chile** (few Chilean outlets, often one per story) get thin; a single investigative piece (CIPER, ProPublica, Agência Pública) is dropped after 4 days although it is context. Proposal: a short list of **context sources** (investigative and analysis) whose single-outlet stories are kept 30 days. |

### Sections and feeds that may bring little that repeats (a proposal, not a decision)

The repository holds **no per-source or per-section count** of multi-outlet stories, and Neon may not be queried from here, so this list comes from the registry only:

| Group | Feeds (count) | Expected behaviour (*hypothesis*) |
|---|---|---|
| Gadgets | applesfera, 9to5mac, 9to5google, macrumors, android-authority, engadget, genbeta, pisapapeles, xataka (9) | they repeat **among themselves** (one Apple rumour, five blogs), so they count as multi-outlet and are kept 30/90 days without adding context |
| Games | vandal, nintenderos, ign, polygon, eurogamer, pc-gamer, nintendo-life (7) | same echo pattern |
| Cars | motorpasion, motor1, carscoops (3) | same |
| Film & TV | variety, deadline, hollywood-reporter, indiewire, collider, tvline, espinof, sensacine, ojo-a-la-tele, chocale (10) | trades repeat each other; little context |
| Sport | espn-us, as-es, as-chile, marca, mundo-deportivo, ole, infobae-deportes, globo-esporte, bbc-sport, sky-sports (10) | match news repeats a lot and is large in volume (Task 14); little context after a few days |
| Context sources (keep) | ciper, propublica, apublica, interferencia, lasillavacia, the-conversation, the-diplomat, global-voices, mongabay, quanta (10) | low repetition by nature, high context value |

About 39 of 138 feeds sit in the first five groups. Options for Javier, cheapest first: (a) **cap retention by topic**: sport and screen stories at 8 days whatever their outlet count; (b) drop the gadget, game and car feeds (~19); (c) drop the Film & TV or Sports section. Measure first with one read-only query from his terminal after 1 January (returns ~138 rows, a few kB):

```sql
WITH s AS (
  SELECT a.story_id, count(DISTINCT coalesce(src.outlet, src.id)) AS outlets
  FROM articles a JOIN sources src ON src.id = a.source_id
  WHERE a.story_id IS NOT NULL GROUP BY a.story_id)
SELECT a.source_id, count(*) AS articles,
       round(100.0 * avg((s.outlets >= 2)::int), 1) AS pct_multi,
       round(100.0 * avg((s.outlets >= 3)::int), 1) AS pct_3plus
FROM articles a JOIN s ON s.story_id = a.story_id
GROUP BY a.source_id ORDER BY pct_multi, articles DESC;
```

## 4. Designs

All three keep: worker in GitHub Actions, Gemini in the worker only, Netlify or Cloudflare for static files, retention on with the slimming of section 3. All three pass the invariants: snapshots go to a database, never to git (no third-party text in the repo); claims and citations are unchanged; ingestion is unchanged; no LLM key outside the worker.

### A. Neon stays, the public site becomes snapshots (recommended)

| Piece | Where |
|---|---|
| Database | **the same Neon project** after the 1 January reset (or a new project in the same account, section 6) |
| Worker | Actions, plus a **publish** stage at the end of each cycle |
| Snapshots | Cloudflare **D1** (one row per list, per story detail, `/sources`), written through D1's HTTP API with a token limited to that database |
| Public API | a Cloudflare **Worker** (~100 lines of JS, read-only binding) answering `/digest`, `/stories`, `/stories/{id}`, `/sources` from D1 with the same JSON |
| Front end | Netlify as today, `/api/*` rewritten to the Worker; or Cloudflare static if Netlify is on credits |
| Fly | retired (`fly apps destroy`) |

| Budget | Expected | Cap | Margin |
|---|---|---|---|
| Neon transfer | worker 0.74 + publish ≤ 4 MB × 527 cycles ≈ 2.1 → **~2.9 GB** (publish read is a target, measure it with the byte-counting bench of Task 30/31) | 5 GB | ~40 % |
| Neon storage | ~380 MB slimmed | 1 GB | ~60 % |
| D1 writes | ~28 lists × 2 languages + ~200 changed stories per cycle ≈ 4.4 k/day | 100 k/day | 95 % |
| D1 reads, Worker requests | one row per request | 5 M rows, 100 k requests/day | large |
| D1 storage | details for listed and 7-day multi-article stories, ~10 to 30 MB (*guess*) | 500 MB | large |

- **Failure modes:** visitors never touch Neon, so traffic cannot exhaust it; if the worker or Neon fails, the site serves the last snapshot (with its age). D1 or the Worker over its daily limit fails until 00:00 UTC, no bill.
- **Code** (~600 to 900 lines with tests): `backend/now/publish.py` (one pass over the 7-day window: story-level fields for all, articles only for the top of each list; reuses `ranked`/`card` logic from `api.py`), a D1 client, a `publish` stage in `worker.py` with a skip-when-late flag, `cloudflare/worker.js` + `wrangler.toml`, `netlify.toml` rewrite, workflow secrets; migration 0006 (`halfvec`, embedding drop job, `raw_items` keep 2 days). `api.py` stays for local use and tests.
- **Lost:** reader mode (`/read` fetches the publisher's page live; porting its robots/netguard logic to the Worker is a security review of its own, so the button links to the original until decided); old story links outside the snapshot set answer "no longer listed"; the web OPML import becomes a local script.
- **Phase 2:** antecedent search runs inside Neon from the worker (pgvector over ~90 k multi-outlet `halfvec` centroids: exact scan or an HNSW index of ~100 to 150 MB, *guess*), so results cost almost no transfer; an edge table (~450 k edges ≈ 40 to 50 MB, *guess*) fits the remaining ~600 MB; each story's subgraph and antecedents go into its D1 snapshot. **Blocks:** live, ad-hoc graph queries from the browser. Bluesky: publishing from the worker fits; reading a continuous firehose needs an always-on process that no design here has (a periodic poll from the worker or a Worker cron would fit).

### B. Neon stays, the live API moves from Fly to Render Free

| Piece | Where |
|---|---|
| Database | Neon as in A |
| API | the same Docker image on Render Free, deployed from `main`; migrations run from the worker (Render's pre-deploy hook is not assumed free) |
| Front end | Netlify with `Cache-Control: public, s-maxage=3600` on lists (whether Netlify caches proxied responses: not verified) |

| Budget | Expected | Cap |
|---|---|---|
| Neon transfer | worker 0.74 + API ~1.1 to 2 GB (more cache misses: Render sleeps after 15 min and loses the in-process cache) ≈ **2 to 3 GB**, **grows with visitors** | 5 GB |
| Render hours | well under 750 | 750 h |

- **Failure modes:** the first visitor after 15 idle minutes waits up to a minute and may hit the proxy timeout (empty page); a link shared widely can exhaust Neon and take the site down until the next month.
- **Code:** smallest (~50 lines: `render.yaml`, cache headers, migration step in the workflow), plus the slimming migration.
- **Lost:** nothing; reader mode stays. **Risk:** Render may ask for a card (sources disagree).
- **Phase 2:** live queries make an interactive graph possible; every antecedent or graph read from the browser costs Neon transfer.

### C. No hosted database: Postgres inside each Actions run

| Piece | Where |
|---|---|
| Database | `pgvector/pgvector` service container in the worker job, restored from the last `pg_dump -Fc` in the **Actions cache** (key `db-<run id>`, restore prefix `db-`) and dumped at the end |
| Public site | snapshots to D1 + Worker as in A |

- **Budget:** no transfer cap at all; storage limited by the 10 GB cache (~150 to 250 MB per dump, *guess*); +1 to 3 min per cycle (*guess*).
- **Failure modes:** the dump is the only copy: eviction, a GitHub policy change or a broken dump loses the history; artifacts are not an option for a backup (anyone signed in can download a public repo's artifacts, which would publish stored extracts); fork pull requests can read the base branch's cache. The terms risk of section 2 grows: Actions becomes the database host.
- **Code:** workflow (~80 lines), a one-off seed workflow that dumps Neon with the existing `DATABASE_URL` secret, publish stage as in A.
- **Phase 2:** most room (no storage or transfer cap, 16 GB runner RAM), but only within the hourly batch.

### Ranking

1. **A.** It removes visitors from the Neon bill, needs no card, keeps pgvector and the code the tests cover, and leaves ~600 MB and ~2 GB of transfer for Phase 2.
2. **B.** Least work, keeps reader mode, but the site's survival depends on traffic and on Render's card policy, and cold starts make the first visit fail.
3. **C.** Free of caps, but one evicted cache loses the history, and it leans hardest on GitHub's terms.

## 5. Order of work (A)

1. Pause the cron job until the code is ready (no transfer is gained before 1 January anyway).
2. Independent review of `retention.py` and `purge.py` (pending since Task 24), then migration 0006 and the slimming, with tests and the byte-counting bench.
3. Publish stage, D1 client, Worker, rewrite; deploy the Worker to a preview first.
4. After the reset: one local `pg_dump` by Javier as a private backup (counts ~300 MB against the new 5 GB; never committed), then `NOW_PRUNE=delete`, then the cron back on, then retire Fly.

## 6. Migration from the current database

- **A and B: no data moves.** The same project resets on 2027-01-01 00:00 UTC.
- **Fast path, if waiting 11 days is not acceptable:** Neon still answers, so Javier could `pg_dump --exclude-table-data=raw_items` now from his terminal and restore into a **new project in the same account**. On Free, going further over costs nothing but may trigger the suspension mid-dump (then retry after 1 January). Creating the project needs the console or the Neon connector; the console currently asks for a paid plan, so this may not be possible before the reset.
- **C:** a one-off workflow dumps Neon into the cache using the secret already in GitHub; nobody handles the URL.
- **The URL never goes in the chat.** Javier sets it in GitHub secrets and in the host's dashboard himself.

## 7. What Javier does himself

| Design | Steps |
|---|---|
| A | Cloudflare account; create the D1 database and an API token scoped to it; add `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_TOKEN` and the database id to the GitHub `production` environment; `npx wrangler deploy` once (or approve a deploy workflow); after the reset: backup, `NOW_PRUNE=delete`, cron on, `fly apps destroy newsofworld-api` |
| B | Render account linked to GitHub; `DATABASE_URL` typed into Render's dashboard; update the Netlify rewrite host; destroy the Fly app |
| C | Cloudflare as in A; run the seed workflow; optionally delete the Neon project later |

## 8. Questions only Javier can answer

1. Do we wait for the reset on **1 January** (site down ~11 days), or try the fast path into a new Neon project now?
2. **History and repetition:** keep single-outlet stories 4 days (with a "context sources" exception) and cap sport and Film & TV at 8 days whatever their outlets? Or drop those sections or the gadget, game and car feeds after the measurement query?
3. **Reader mode:** can it be paused (design A), or is it a must (design B)?
4. Does Netlify's billing page show **credits**? If yes, the front end should move to Cloudflare static too.

## 9. Implementation status (design A approved by Javier, 2026-12-20)

**Step 4, the publish stage: built, not merged, not deployed.**

- `backend/now/publish.py`: asks the API code itself (`create_app` through `TestClient`) for the 28 lists (digest and stories, 7 sections, trend and recent), the page of every listed story in English and Spanish (the Spanish page differs only in the summary, taken from the stored row, so the articles are read once), and `/sources`; writes them to D1 as `snapshots(key, body, hash, updated_at)`. Only rows whose hash changed are written; the hash ignores `score` (it decays with the clock and the front end does not show it); rows no list refers to are deleted; `meta:published` is written last and drives the cadence.
- Worker: stage `publish`, the last one (after retention), on only when `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_DATABASE_ID` and `CLOUDFLARE_D1_TOKEN` are set (secrets in the `production` environment); `NOW_PUBLISH_EVERY_MIN` (default 90, Javier's decision on 2026-12-20 after the measurement below) is the shortest time between two snapshots; `skip_when_late`; a D1 failure turns the cycle red and loses nothing else.
- Tests: 12 new (snapshot equals the API answer byte for byte as data, second publish writes nothing, deletions, cadence, token never in an error, settings with empty secrets, worker integration and failure). Full suite 550 passed; ruff and mypy clean.

**Known gap against the budget of section 4.** The doc assumed one pass of at most 4 MB per cycle. This implementation reads the lists the way the API does (about 28 list reads, each up to ~0.9 MB in the Task 31 bench, which had artificial ties) plus one read per listed story page: the real cost per publish is **not measured** and could be several MB to ~25 MB. With the default cadence (hourly) that could exceed the 5 GB allowance; with `NOW_PUBLISH_EVERY_MIN=360` the same read would be about a quarter of that. It must be measured with the byte-counting bench (Task 30/31) before this goes live; until then publishing stays off by default.

**Not built yet:** the Cloudflare Worker that serves the rows, the D1 database and token (Javier's account), the `netlify.toml` rewrite, the slimming migration (step 2), the section measurement query (step 3).

**Opus review of the publish stage (2026-12-20): no Critical, four Important, all fixed.** (1) The cadence drifted to twice the setting (the stamp is the stage's start time): 15 minutes of slack (`CADENCE_SLACK_MIN`). (2) The stage could run past the deadline and starve retention: it is now the last stage, checks the deadline before each write (`PUBLISH_RESERVE_S`) and ends `partial` without deleting or stamping, so the next cycle continues (hashes make what was written free). The Cloudflare API rate limit for D1 is not verified. (3) `list:stories:*:recent` was never asked by the front end: dropped (21 lists, not 28). (4) A dead D1 no longer costs a read of Neon: D1 is asked (schema, known hashes) before the build. Minor, also fixed: only a 404 drops a story page (any other status is a fault), only the keys this stage owns are deleted, the API's `httpx` client is closed, an `assert` became an explicit error, a body over 1.5 MB is skipped with a warning, secret names in section 7. Accepted: the summaries for the Spanish pages are read in a second session (the cycle lock keeps the worker from writing meanwhile); `TestClient` runs in production code.

**Measured transfer of one publish (2026-12-20, Sonnet agent, commit `5cd9087`).** Synthetic bench (20,000 stories, 30,687 articles, 138 sources, 300 summaries; byte-counting TCP proxy between the code and Postgres; scripts were in the session scratchpad, not in the repo):

| Run | MB read from Postgres | SQL statements | Seconds |
|---|---|---|---|
| `build_snapshots`, unique timestamps | **5.32** | 1,501 | 6.9 |
| `publish()` first run (706 rows written to D1) | 5.32 | 1,501 | 7.0 |
| `publish()` second run (nothing written) | 5.32 | 1,501 | 7.2 |
| after +400 articles, +100 stories (a normal hour) | 4.66 | 1,382 | 5.4 |

Split of the 5.32 MB: the 21 lists 3.76 MB (71 %, about 179 KB each), the story pages 1.31 MB (342 requests), sources 0.02 MB, the rest about 0.2 MB. Bodies: 706 keys, 4.53 MB (lists 1.27, pages 3.19); the largest is 112 KB. Ties in the timestamps did not make it worse (5.1 MB). Uploaded to D1: 0.79 MB on the first run.

Against the budget: the design asked at most 4 MB per publish (3.98 MB for 527 cycles in 2.1 GB); the real 5.3 MB is **about 33 % over**. Hourly publishing is 527 × 5.32 MB = **2.8 GB** a month, plus the worker's 0.74 GB = about **3.5 GB of the 5 GB** (70 %; the design wanted a 40 % margin). Every 90 minutes is about 1.9 + 0.74 = 2.6 GB (about 48 % margin). The bench is synthetic and uniform over 7 days: real traffic and clustering may differ, and the real database is larger than the bench (the reads are of the top of each list, so it should not scale with the size, but that is not measured). The first `publish` in production is the measurement that counts: compare `data_transfer_bytes` before and after.

**Correction (Task 36, 2026-12-22):** hourly cycles with `NOW_PUBLISH_EVERY_MIN=90` (15 minutes of slack) publish every two hours: about 9 publishes a day (about 12 with extra scheduled runs), so less transfer than the figures above (about 1.4 to 1.9 GB a month for publishing, computed, not measured). For a publish every cycle, set the variable to 60 and recheck the transfer.

**Change (Task 36):** a story page that drops out of the lists is no longer deleted by the next publish: it stays 7 days (pages of a purged source go at once). Details and the D1 estimate (about 90 to 270 MB, computed) in `task-35-cloudflare-worker.md` §3.4. The statements above that rows no list refers to are deleted apply to that rule.
