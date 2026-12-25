# Handoff: what NOW is today and how to work on it without breaking it

> **Paused since 2026-12-25.** Read [RESUMING.md](RESUMING.md) first.

Written 2026-12-10 (rewritten at about 21:50 UTC, after Task 27 was merged and deployed and Task 28 was prepared) for a new Claude session (or a new person) taking over. It replaces the handoff of 2026-12-08, which was written when Tasks 1 to 7 were done and had gone stale. Everything here was checked against the repository and the live runs on that date; what was **not** checked is in section 9. The repository is public: nothing here is a secret and nothing secret may be added.

Conversation with the owner (Javier) is in Spanish; the repository is in English.

## 1. What NOW is

NOW (News of World) groups articles from many outlets and languages into **stories**, ranks them by how many **distinct** sources report them (a wire republished by thirty outlets counts once), and summarises each story with an LLM where **every claim links to the article that supports it** or says "no source". The central idea (Phase 2, not built yet): a story is a collection of earlier events, so each story will show 3 to 5 real, linked antecedents ("How we got here"), with a cap and an "end of the road". It is a portfolio project, not a product (Sonnet as the main model, few tokens).

| Piece | Where | Notes |
|---|---|---|
| Worker | GitHub Actions, workflow `worker`, environment `production` (main only) | started **every hour at :00 by cron-job.org** through the Actions API; GitHub's own schedule is unreliable |
| Database | Neon (Postgres 18 + pgvector), project `royal-night-50608459`, branch `production` | worker uses the direct URL (`DATABASE_URL_UNPOOLED` preferred) |
| API | Fly.io app `newsofworld-api`, read-only, no LLM key | **deployed by hand**: `fly deploy --ha=false`; Netlify does not deploy it |
| Front end | Netlify, https://now-newsofworld.netlify.app, deploys from `main` | `/api/*` rewrite to Fly |
| LLM | Gemini `gemini-3.5-flash-lite` (free tier); DeepSeek is the alternative behind the same adapter | key only in the worker's secrets |

Stack: Python 3.12, FastAPI, SQLAlchemy, Alembic (migrations 0001 to 0005), React 19 + TypeScript + Vite + react-router 7, Vitest, Playwright with axe. Licences: code PolyForm Noncommercial 1.0.0, docs and source registry CC BY-NC-SA 4.0.

## 2. Read in this order

1. `CLAUDE.md`: invariants and working mode (the short list that must not be broken).
2. This file.
3. `docs/superpowers/specs/2026-12-07-now-design.md`: the approved design (the "why").
4. `DESIGN.md`: the interface. **It comes before any component**; every front-end change updates it first.
5. `docs/reviews/phase1-ledger.md`: one entry per task with the rulings and why. The real signatures differ a little from the plan; the ledger says how.
6. `docs/tasks/task-NN-*.md`: the spec and result of each large task.
7. `docs/architecture.md` and `docs/deployment.md`: topology, how to deploy, what was verified and what was not.
8. `README.md`: the environment variable table and how to run it.

## 3. State on 2026-12-10

`main` holds Tasks 1 to 27 (Task 27 merged as `c30390e` after Javier deployed the API; migration 0005 applied, confirmed by `bbc-sport` showing `outlet: bbc-world` in `/sources`). **Task 28 (`remove-guardian-nyt`) is merged and done**: merged at about 19:15 Santiago (22:15 UTC); the registry has 138 sources (9 of them sections of another feed's outlet). Javier ran `scripts/purge_sources.py` on 2026-12-10 around 22:15 Santiago: the dry run said `articles=443, raw_items=443, stories_changed=89, stories_deleted=328, sources=10`, then he ran `--apply` and redeployed the API (`fly deploy --ha=false`) and reported the expected result ("Sí, aparece eso", an answer to a check of `/sources?limit=200` showing no `guardian-*`/`nyt-*` and total 138; the exact total was not pasted). **Verified** in the 02:00 UTC cycle (23:00 Santiago, run on `2508686`): "of 138 sources" (148 before), no errors at all, 13 summaries rewritten (the repaired stories), `retention (report): stories 340, articles 345, raw_items 0`. 502 backend tests, 61 Vitest tests, 107 Playwright tests (accessibility included).

**Neon transfer (2026-12-11):** Neon e-mailed that the project had used 82% (4.1 GB); the console later showed Network transfer 4.75 GB of 5 GB (95%), Compute 4.88 CU-hrs, Storage 0.13 GB of the Free plan's 5 GB monthly public network transfer; at 100% the compute is suspended (worker fails, API down) until the period resets or the plan changes (upgrade to Launch and back to Free resets the allowance; Launch has no minimum fee but bills usage). By reading the code the cause was the worker reading the centroid of every story of the week (topics stage) and of the 72 h window (clustering) on every hourly cycle; Task 29 removes that (no schema or API change). **Not measured**: the real numbers are in Neon's console (Billing, usage) and the start date of the billing period is not known to the assistant. Task 29 was merged at 10:58 Santiago on 2026-12-11; the first cycle with it is the 11:00 one. With 0.25 GB left, pausing the cron job in cron-job.org is the safe measure until the usage page shows the drop; the usage curve is the proof.

The first worker cycle with the Task 27 code was the one of **22:00 UTC on 2026-12-10** (run on `ed78466`): success in 3 m 1 s, 123 feeds fetched, 494 new articles, one routine error (`un-news` 404), `retention (report): stories 339, articles 345, raw_items 0`, nothing about `sources.outlet` or `deleted_urls`. The 21:00 cycle ran on the previous commit and was healthy ( 125 of 148 feeds fetched, 512 new articles, one routine error `france24-english: HTTP 403`, `enriched 3 of 30 attempted` is normal because 27 summaries were still current, `retention (report): stories 339, articles 345, raw_items 0`).

| Stage | What | Doc |
|---|---|---|
| 1 to 9 | Core: ingestion, normalisation, embeddings, clustering, trend score, cited summaries, API, reader mode, OPML, hardening | plan `docs/superpowers/plans/2026-12-08-now-fase1-nucleo.md`, `docs/tasks/task-8-*`, `harden-critical-findings-phase1.md`, `docs/reviews/phase1-risk-review.md` |
| 10 | `DESIGN.md` approved 2026-12-09 | `DESIGN.md` |
| 11 | Minimal front end | `docs/tasks/task-11-frontend-minimal.md`, `docs/reviews/task-11-frontend-review.md` |
| 12 | Deployment (Fly, Neon, Netlify, Actions) and first real run | `docs/tasks/task-12-deployment.md`, `docs/deployment.md` |
| 13 | Sections World/Chile/Business/Technology/Health/Film & TV by embeddings, 82 sources, wide-screen layout | `docs/tasks/task-13-sources-and-sections.md` |
| 14 | Sports section and sources | `docs/tasks/task-14-sports.md` |
| 15, 16 | Richer list rows, one Digest page (Today/Latest/Week), summaries in English or Spanish | `task-15-lists.md`, `task-16-summary-language.md` |
| 17 | Loading screen, Home with manifesto, sources summary | `task-17-home-and-sources.md` |
| 18, 19 | Back link; weather in the header (browser calls Open-Meteo directly) | `task-18-back-link.md`, `task-19-weather.md` |
| 20 | Stage timings and a cycle deadline in the worker | `task-20-worker-timing.md` |
| 21 | Ingestion speed: 8-day age cut, clustering in memory, one statement per feed, parallel fetch | `task-21-ingestion-speed.md` |
| 22 | Health section also holds science; 21 science/health feeds | `task-22-health-science.md` |
| 23 | LLM providers retry after 429/503 | `task-23-llm-retry.md` |
| 24 | Retention by number of outlets (**deletion is off**, see section 8) | `task-24-retention.md` |
| 25 | Better clustering-evaluation sample | `task-25-eval-sample.md` |
| 26 | **Document only**: where antecedents will come from | `task-26-antecedents-from-archives.md` |
| 27 | Fixes from the independent review of Tasks 20 to 25 (migration 0005: `sources.outlet`, tombstones) | `task-27-review-fixes.md` |
| 29 | Cut the data the worker reads from Neon (Neon warned at 82% of 5 GB of transfer on 2026-12-11) (merged 2026-12-11 10:58 Santiago as `0fa640b`; independent Opus review ordered after the merge) | `task-29-egress.md` |
| 30 | Fixes from the Opus review of Task 29 (clustering equivalence, less transfer in topics/cluster/`/read`, API list cache `NOW_API_CACHE_S`, `CycleReport.notes`) (merged 2026-12-11 as `2de09b1`; **API deploy pending**) | `task-30-review-fixes.md` |
| 32 | Summaries for stories that need one, API cache 3600 s, quiet hours 03:00-10:00 UTC in the worker workflow (`NOW_QUIET_UTC`) (merged 2026-12-12; the cache needs an API deploy; the quiet hours and summaries act from the next cycle) | `task-32-automation.md` |
| 31 | The API ranks lists with a score upper bound in SQL instead of reading the whole 7-day window (measured locally: 18 MB to under 1 MB per `/stories`); fixes of its own Opus review (REPEATABLE READ snapshot, one rebuild per expired list, summaries only for listed stories) (merged 2026-12-11 as `ad7570b`; **API deploy pending**) | `task-31-api-ranking.md` |
| 28 | Guardian and NYT feeds out (Javier: "Quita los ocho"); purge script for what was stored (merged; **purge pending**) | `task-28-remove-guardian-nyt.md` |
| Home update (2026-12-10) | Home shows the day's five most covered stories; the word "independent" became "distinct" in the interface | ledger, `DESIGN.md` 5.1, 5.2, 5.14 |

Next on the roadmap: Phase 2 (information graph, antecedent chains), a language filter for the news. Task 6 labelling is done (see below). Nothing in Phase 2 has a written implementation plan: ask before writing one.

## 4. How a cycle works

`python -m now.worker` runs the stages in order, each logged with its duration: **ingest, normalize, embed, cluster, topics, enrich, retention**. Budgets: ingest 20 min (`INGEST_BUDGET_S`), cycle deadline 38 min (`NOW_CYCLE_DEADLINE_S`), 240 s reserved for clustering, workflow `timeout-minutes: 45`, concurrency group `worker`. A stage marked `skip_when_late` is skipped when the deadline is near, and `skipped` in the final JSON says so. The report JSON has `fetched`, `new_articles`, `new_stories`, `enriched`, `errors`, `timings`, `skipped`, `retention`. Exit code 1 on non-routine errors or when more than half of the enrichments fail; routine feed errors (a 404, a 403, a 429) are reported, not fatal.

Typical hour (2026-12-10): 111 to 689 new articles, 3 to 6 minutes, `skipped` empty. Known recurring feed failures (routine, not fatal): `un-news` 404, `times-of-israel` 403, `france24-english` 403, `scmp` and `independent-world` and `rest-of-world` sometimes 429, `colombia-reports` and `ojo-a-la-tele` connection timeouts. `live-science` and `space-com` left the registry in Task 27. The report numbers `enriched` against `enrich_attempted`: only summaries written anew count, so 3 of 30 is normal.

## 5. Design decisions that explain the code

**Product and data**
- A story counts distinct sources, not outlets. A second-language edition of an outlet already listed (BBC Mundo, France 24 en español…) is left out on purpose: its translation would look like a new origin.
- No single left-right score. Each outlet has a descriptive profile with provenance; the profiles are agent drafts pending Javier's review.
- **Lists show the primary article's own extract, never a model claim** (ruling FE-3): a claim without its marker would break the citation rule. Claims live on the story page. The Home reuses the same row.
- Sections come from embeddings (topics), not from the feed. Sport lives only in Sports (World and the Digest exclude it). The Chile section needs the Chile contest (`stories.chile`, stored by the worker). Health and science share a section ("Health & Science").
- Reader mode is on demand and transient: the repo and the database hold no third-party article text beyond feed metadata.

**Ingestion**
- Items older than **8 days** are not stored (`MAX_ITEM_AGE_DAYS`). Feeds are fetched by 8 threads (`NOW_FETCH_WORKERS`), network only; the database is touched only from the calling thread. One multi-row `INSERT … ON CONFLICT DO NOTHING RETURNING` per chunk of 500, with a per-item savepoint fallback. A per-domain limiter spaces requests.
- Clustering assigns pending articles **in memory**: stories loaded once, cosine threshold **0.78 (checked against labels on 2026-12-13: F1 0.896)**, ±72 h window, bulk updates, per-article containment. `assign_story` stays as the reference rule and a test checks equivalence.
- Feeds must be `https://` (a test enforces it). The redirect rule that blocks https to http is not to be relaxed.
- `enrich_story` returns True only when a summary was (re)written; False when the content hash did not change (not a failure).
- LLM retry (Task 23): 429/503 wait 5, 15, 45 s or `Retry-After` up to 60 s, at most 300 s per provider per run.

**Retention (Task 24, deletion off)**
- Keep by number of distinct outlets, counted from the story's newest article: 1 outlet, 8 days (Javier's rule: reward information that more sites carry); 2 outlets, 30 days; 3 or more, 90 days (my choice, so antecedents can come from the own database). Deletes story, articles, summaries, loose articles and `raw_items` older than the shortest keep time; 2000 stories per cycle. `NOW_PRUNE` = `report` (default, counts only) / `delete` / `off`. The first keep time cannot be below 8 days. Chile has no exception.

**Terms of use found (Task 26)**
- The Guardian Open Platform (§5, §6(g)) and the NYT API terms forbid keeping the content and using it with AI or machine learning. **Neither may be a source for storage or for the LLM chain, and no keys are to be created for them.** Javier decided on 2026-12-10 to remove all eight of their feeds (Task 28); do not add them back without reading their RSS terms (a test guards it). Antecedents will come from the own database (90 days for stories with three or more outlets) and possibly GDELT (terms not yet read).
- The free Gemini tier may use inputs to improve Google products.

**Front end** (all in `DESIGN.md`)
- Reading column 36 rem; two columns from 64 rem and three from 90 rem for lists; header has Home, Digest, Settings only (Sources is reached from the Home). No logos of outlets (trademarks). Motion only in answer to an action; `prefers-reduced-motion` removes it. Tap targets 44 px. CSP is `default-src 'none'` with `connect-src` for exactly three weather hosts.
- Interface term for the count: **"distinct sources"** ("fuentes distintas"). The API field is still `independent_sources` (kept to avoid a contract change) and the source *type* `independent` is a different concept.
- Weather: the browser calls Open-Meteo and BigDataCloud directly, only after the visitor chooses a place; the place stays in `localStorage`.

## 6. Invariants and the tests that guard them

Do not weaken these without asking Javier. The list is in `CLAUDE.md`; this is how each is held:

- No third-party article text in the repo: fixtures are synthetic; review before committing any sample.
- Every AI claim links to a real article: the enrichment step validates citations; unsupported claims get the label "no source".
- Ingestion is idempotent and concurrency-tested (two processes, same URL): keep `test_ingest.py` and the hardening tests green after any change to `ingest.py`.
- AI keys only in the backend; the API image has no LLM code path.
- Tests never touch `DATABASE_URL`: they use `NOW_TEST_DATABASE_URL`, whose name must end in `_test` (it is wiped).
- Tests must not carry fixed dates that age out: ingestion drops items older than 8 days, so dates are relative to now (`freeze_app_clock`, `FIXTURE_NOW`). Two time bombs of this kind were already found and fixed.

## 7. Working in the sandbox (what bites)

- Start Postgres before pytest: `service postgresql start; sleep 3`. It stops after a context reset: forgetting it gives about 100 errors that look like code bugs.
- Backend: `backend/.venv/bin/python`; `make check` (ruff, mypy, pytest, pip-audit, licences). Front end: `cd frontend && npm run typecheck && npm test && npm run e2e`; Playwright needs `CHROMIUM_PATH=/opt/pw-browsers/chromium`; the e2e run takes about 75 s, so launch it in the background and poll.
- The sandbox **cannot reach** outlets, Fly, Neon, the Guardian or the NYT. Feed checks are run by Javier from his computer with `backend/scripts/check_feeds.sh`; he pastes the output. The API cannot be called from here, so a Fly deploy can only be verified by him.
- Foreground commands over about 120 s are moved to the background: use `until` loops with `timeout 100`.
- Reverting a file with `git checkout <file>` is blocked by the auto-mode classifier; for mutation tests, copy the file first and restore the copy.
- Never ask Javier to paste a token or key into the chat. The cron job's fine-grained PAT (this repository, Actions read and write) lives in cron-job.org only; its expiry date is his to track.
- The cron call: `POST https://api.github.com/repos/XavierDevx/newsofworld/actions/workflows/worker.yml/dispatches`, headers `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, `Content-Type: application/json`, body `{"ref":"main"}`, success is 204. A 401 once turned out to be a typo in a header name.

## 8. Pending

- 2026-12-22: `integration-36` merged (see the status in `CLAUDE.md`). Javier: deploy Fly and Netlify, check the health alert mail (`docs/deployment.md`, disable and re-enable the workflow from your account), answer the questions in `task-42-43-design`. Redesign (Task 34 T3 to T6) is unblocked: cool grey, Newsreader, live stories first, one line animation.

- Task 35 (Cloudflare Worker): T1 to T4 and the Opus review fixes are merged (2026-12-20, `72e10d1`). Deployed 2026-12-22 to `https://now-api.newsofworld.workers.dev`; `/health` answers 503 `empty` (the first two deploy runs are red only because the new subdomain had no TLS certificate yet). Set in `production`: `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_DATABASE_ID`, `CLOUDFLARE_DEPLOY_TOKEN`. Javier adds `CLOUDFLARE_D1_TOKEN` on 2027-01-01 (step 4 of section 9 of `docs/tasks/task-35-cloudflare-worker.md`): adding it turns publishing on at once, since the worker still reads Neon (section 5.1 assumes Neon is suspended, which was not the case on 2026-12-22). Nothing points Netlify to the Worker. Known gap until T6: `/read` is 404. Open: T5 to T9.
- Task 34, T1 (front-end fixes) and T2 (story header with outlets, countries and timing) are merged (2026-12-20, `fed5af7`); deploy to Netlify is Javier's. T3 to T6 wait for Javier's answers to the four questions in the document.
- Task 33 (free hosting, design A, `docs/tasks/task-33-free-hosting.md`): **the publish stage is merged but off.** It copies the API's answers (21 lists, story pages in English and Spanish, sources) into Cloudflare D1 at the end of a cycle, every `NOW_PUBLISH_EVERY_MIN` minutes (default 90; with hourly cycles that is every two hours, about 9 a day, Task 36), reading about 5.3 MB of Neon each time. It switches on when the secrets `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_DATABASE_ID` and `CLOUDFLARE_D1_TOKEN` exist in the `production` environment. Context: Neon's 5 GB transfer allowance was passed (5.38 GB on 2026-12-20; the period resets 2027-01-01), its console asks for a paid plan, the site shows no news; Javier will not spend money. **Not built:** the Cloudflare Worker that serves the rows, the D1 database and token (his account), the `netlify.toml` rewrite, the slimming migration (retention on, `halfvec`, drop article embeddings), the section measurement query. Cause of the empty site not verified (Fly API or Neon refusing the API's connections).

**Reading a cycle** (the 22:00 UTC one is done, healthy): `gh run list --repo XavierDevx/newsofworld --workflow worker.yml --limit 3`, then `gh run view <id> --log`; `gh` works from the sandbox for this repository, not for `actions/*`. Look for success, errors only from routine feeds, and the `retention (report)` line. Retention is in `delete` mode since 2026-12-22.

**Neon transfer first (2026-12-11, after the merge of Tasks 30 and 31):** `main` holds both; the worker already runs them from the next cycle (GitHub Actions checks `main` out), the API only after Javier runs `fly deploy --ha=false` (until then every `/stories` request still reads about 18 MB). Measured locally on a database of production size behind a byte-counting proxy: worker cycle 4.4 MB (Task 29) to 0.8 MB (Task 30); `/stories` 18 MB to under 1 MB (Task 31); the figures are synthetic and the bench has artificial ties, so real ones should be lower. Neon's page showed 4.77 GB of 5 GB (0.23 GB left) when this was written, the period started on 9 Dec (resets about 9 Jan), the cron was still running and Javier was considering not updating at night (00:00 to 07:00 Santiago = 03:00 to 10:00 UTC; saves 7 of 24 cycles). Even at about 1 MB per cycle plus the API, 0.23 GB lasts about a week to ten days, not the 28 days left; the Launch-then-Free round trip (resets the allowance, no minimum fee) or fewer cycles are the levers he has. **Next session: ask for the usage number and its time; with two readings a few cycles apart compute MB per hour.** Accepted limits of the Opus review of 30 and 31 (purge takes no cycle lock: pause the cron before `purge_sources.py --apply`) are in `docs/tasks/task-31-api-ranking.md`. Still not done: binary or half-precision vectors, worker every two hours.

**Task 28: done** (merge, purge, API redeploy). Verify in the first cycle after it that the ingest log says 138 sources and no error mentions the removed feeds. If a cycle ever says 148 again, the rows came back: something re-created them (check `git log` on `sources/sources.yaml`).

**For Javier, later**
1. ~~Turn retention deletion on~~ **Done 2026-12-22 20:00 UTC** (`NOW_PRUNE=delete`; first cycle: 2,000 stories, 2,045 articles, 44,251 raw items; 29,461 stories were expired that day). Snapshot `antes-de-now-prune-2026-12-22` in Neon (restore not tested). To switch off, delete the variable. Do not run `purge_sources.py --apply` without reading finding I4 of `docs/reviews/retention-purge-review.md`.
2. ~~Label the clustering sample~~ **Done 2026-12-13.** Task 6 evaluation (2026-12-13): pairwise F1 **0.896** at threshold 0.78 (>= 0.80 required, so the threshold stays). 115 labelled articles from two samples (the first from Neon via the MCP connector, the second chosen among stories with 2 or more distinct outlets); labels unified by event by Javier (Serbia blast 33 articles, Israel government change 32). Detail: no system story mixed different events (0 false merges); errors are all over-splitting (Israel 26 of 32 together, one football match split across 4 stories), which matches ~70 % of new articles opening a new story. Limits: the sample comes from stories the system already grouped and two big events dominate the pair count, so it says little about missed merges; lowering the threshold was not tested. The sandbox needs `sentence-transformers` in the venv and the hosts huggingface.co, cas-server.xethub.hf.co and us.aws.cdn.hf.co allowed to run it.
3. Find correct addresses for `medical-news-today` and `agencia-sinc` (404), `the-lancet` (403) and an https address for `live-science` and `space-com` (`curl -sIL -A "NOW-NewsOfWorld/0.1" <feed> | grep -iE "^(HTTP|location)"`).
4. Enable failure emails in cron-job.org and note the PAT's expiry.
5. Review the agent-drafted source profiles (quality `medium` by default).
6. Try the weather on the deployed site (never exercised against the real services).
7. SNT-13: `worker.yml` and `ci.yml` pin actions by major tag (`actions/checkout@v7`, `setup-python@v7`, `setup-node@v7`, `cache@v6`) and the worker passes both LLM keys. Pinning by commit hash needs the hashes: this sandbox cannot look them up (no access to the `actions/*` repositories), so either Javier runs `gh api repos/actions/checkout/git/ref/tags/v7` (and the same for the other three), or he asks the assistant to request read access to those four public repositories.

**For the assistant, only if asked**
- An independent (Opus) review of `now/retention.py` and of `now/purge.py` before deletion is switched on and before `--apply`: both were written and mutation-tested by the author only. Tasks 21 to 25 and 28 have had no independent risk review of the kind `CLAUDE.md` requires for ingestion, data or source policy (Task 27 was the review of 20 to 25).
- Pacing between LLM calls (the free tier gave 12 429s in one burst of 30 calls); the per-minute limit is unknown.
- A Phase 2 implementation plan, with a decision on antecedent sources.
- List scroll restore on Back; Fahrenheit or hide option for the weather.
- An Instagram channel was discussed and **parked** (2026-12-10): it conflicts with the link-every-claim rule, copyright of outlet text, and it would amplify clustering errors that are not yet measured. If it comes back, only with a format built from our own data (the coverage timeline, countries, counts), no extracts, images or logos.

**Facts learned while checking deployments (2026-12-10)**
- `/sources` `total` counts the registry plus every database row not in the registry, so a feed removed from the registry keeps counting until its row is purged. It does not tell old code from new. Look at a field only the new code fills (`outlet` on `bbc-sport`). The Fly host and Netlify are blocked from the sandbox: only Javier can open them.
- A 404 `{"detail":"Not Found"}` from the API is FastAPI's answer to a path that does not exist (the root `/`), not a failed deploy; the routes are `/digest`, `/stories`, `/sources`, `/read`.
- `fly deploy` ships whatever is checked out locally: deploy from the branch that has the code, not from `main` before the merge.

## 9. Not verified (treat as risk)

- Real effect of Tasks 21 and 24 on the Neon size: no measurement yet; about 300 to 400 new articles arrive every hour and nothing is deleted until `NOW_PRUNE=delete`.
- Gemini and DeepSeek adapters have only run against Gemini in production; DeepSeek only against simulated answers.
- What Netlify forwards to Fly in `X-Forwarded-For` (the shared rate-limit bucket is assumed), and Netlify's proxy time limit against the reader's 30 s deadline.
- Classifier accuracy of the Health & Science section and of the topics in general.
- The CI licence gate only fails on AGPL; an allow-list would be tighter.
- Profiles of the 138 outlets (146 on `main` until Task 28 is merged) are drafts from general knowledge.
- `now/purge.py` ran once on real data (2026-12-10, see section 3); if it is used again, dry run first.
- Whether the retention rule by outlet changes the report numbers: 339 / 345 at both 21:00 (old code) and 22:00 (new code); the line does not say which rule produced it.

## 10. Skills used, and what to use next time

**Used in this project** (recorded in the repository and the session; the full list of earlier chats cannot be recovered, so treat this as the verifiable part):
- Project skill `.claude/skills/elegir-estrategia-desarrollo`: chose the development strategy at the start (`references/casos.md`).
- `frontend-design` (plugin): visual decisions for the interface; design review installs are documented in `docs/SETUP-SKILLS.md` (taste-skill, anti-slop).
- Strict TDD (failing test first), mutation checks by hand on new logic, a ledger entry per task, independent reviewers (another agent, Opus for the final branch review) on risky changes.
- A `web-fetch` sub-agent could not read the Guardian and NYT hosts; the terms were pasted by Javier instead.
- `neon:neon-postgres` was loaded once but is of little use here: the Neon CLI and MCP connection are not available from the sandbox.

**Suggested for the next instance** (none of these is installed or created by this note; Javier decides):
- `superpowers:test-driven-development` and `superpowers:verification-before-completion`: this is already the working method; run the verification before saying "done" and quote the command output.
- `superpowers:systematic-debugging` for CI reds and live failures (the cron 401, the 429 burst and the test-ordering errors were all solved by reading evidence before changing code).
- `code-review` / `superpowers:requesting-code-review` and `security-review` for the independent review that `CLAUDE.md` demands on ingestion, reader, netguard, retention and registry changes.
- `frontend-design` plus the anti-slop skills (see `docs/SETUP-SKILLS.md`) for any new component, after `DESIGN.md` is updated.
- Javier's own `depurar-api-causa-raiz` and `verificar-antes-de-cerrar` fit the same jobs (a failing API call, closing a change that touches a live system) even though they were written for Qlik and Snowflake scripts.
- A small project skill for **reading a worker cycle** (Actions run → report JSON → what is normal) would remove the most repeated manual step. Worth creating only if he asks.

## 11. How to work, from what went right and wrong

1. **Ask before building plans or solutions**; the owner evaluates each proposal. A request names the goal: confirm the unclear points in a few questions, then build. State the default you chose and how to change it.
2. **Fix open review findings before a new task** (`CLAUDE.md`). Whatever cannot be closed becomes an accepted limit, written in the report and the ledger.
3. **Document first for large tasks** (schema, public API, registry, legal policy, more than one module): `docs/tasks/task-NN-*.md` with the owner's literal words, then code. Small bounded changes go straight in with tests and the decision in the commit message.
4. **One branch per task, merge only when told** ("Si, merge"), and ask in a paragraph of its own that names the branches. After a merge, update `CLAUDE.md` status and the ledger in the same change so they do not go stale again.
5. **Say what was and was not verified.** The sandbox cannot see the live services; name what only Javier can confirm (Fly deploy, feeds, Neon size) and give him the exact command or the exact place in the UI.
6. **Prefer evidence from the real runs**: `gh run view <id> --log` shows the report JSON of every hourly cycle; read it before and after touching the worker.
7. **Test the new logic against mutants** (change the boundary, drop the bound, see if a test fails); several tests were rewritten because a mutant survived.
8. **Be direct with the owner**: no cheap validation, point out gaps in the reasoning, show trade-offs with a recommendation, not a survey.
9. **Commit messages** carry the decision and the reason; attribution lines come from the session's instructions.
10. **Public repo**: no secrets, no personal data beyond what is already in the repository, no third-party text.

**Neon reading (2026-12-12):** the Neon MCP connector can read the project's `data_transfer_bytes` with `describe_project` (project `royal-night-50608459`; the value rolls up about 1 minute past each hour). 4.923 GB of 5 GB at 19:10 UTC; one cycle 1.38 MB; the cap ends 2027-01-01. Without the Launch-then-Free reset in Billing (Javier's, two clicks) the allowance runs out in about a day and a half and the site goes down until 1 January. Check it first thing in the next session.
