# Task 35: the Cloudflare Worker that serves the snapshots (implementation plan, no code)

Design A of [Task 33](task-33-free-hosting.md) (approved by Javier on 2026-12-20). The publish stage (`backend/now/publish.py`) is merged and off. This plan covers what is still missing: the Worker that serves the D1 rows under the API's paths, its tests, its deployment, the Netlify switch and the steps only Javier can take. Nothing here is implemented. Large task by `CLAUDE.md` (public API, more than one module, deployment), so code waits for Javier's go-ahead on section 0.4.

Constraint, unchanged: **$0, no card, no surprise billing.** Javier does not want to touch things he cannot follow: his part (section 9) is in Spanish, numbered, with where to click.

## 0. Read this first

### 0.1 Certain (seen in the repository or reported by Javier)

| Fact | Where |
|---|---|
| Javier created a Cloudflare account and **signup did not ask for a card** | Javier, 2026-12-20, through the coordinator (observed by him, not by the assistant) |
| D1 rows are `snapshots(key TEXT PRIMARY KEY, body TEXT, hash TEXT, updated_at TEXT)`; keys `list:{digest\|stories}:{section}:{sort}`, `story:{id}:{en\|es}`, `sources`, `meta:published` (body = ISO stamp, written last) | `backend/now/publish.py` |
| Lists stored: `list:digest:{7 sections}:{trend,recent}` and `list:stories:{7 sections}:trend` (21). `list:stories:*:recent` is **not** stored | `publish.py` `LIST_VIEWS` |
| `sources` row holds the whole registry as `{"sources": [...], "total": N}`, without `limit`/`offset` | `publish.py` `build_snapshots` |
| Bodies are stored with `sort_keys=True`: equal **as data** to FastAPI's answer, not byte for byte (FastAPI keeps insertion order) | `publish.py` `_dump` |
| The front end asks `/digest[?section=&sort=recent]`, `/stories[?section=]`, `/stories/{id}[?lang=es]`, `/sources?limit=500&offset=N`, `/read?url=` | `frontend/src/api.ts` |
| The front end treats 404 and 422 as "does not exist" (no retry), anything else non-2xx as "could not load, retry"; it reads only `detail` from an error body; a 403 from `/read` is the only answer whose `detail.original_url` it links | `frontend/src/components/Remote.tsx`, `pages/Reader.tsx` |
| The service worker never caches `/api` | `frontend/public/sw.js` |
| The worker job already passes `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_DATABASE_ID`, `CLOUDFLARE_D1_TOKEN` from the `production` environment; the stage is off while any is empty | `.github/workflows/worker.yml`, `backend/now/config.py` |
| Quiet hours 03:00 to 10:00 UTC: no cycle, so no publish, in that window | `worker.yml` (`NOW_QUIET_UTC`, default `3-10`) |
| Neon is over its transfer allowance until **2027-01-01 00:00 UTC**: the first real publish cannot happen before then | Task 33 §1, HANDOFF §8 |

### 0.2 Assumed (from search results; the official pages could not be opened)

The sandbox could not open `developers.cloudflare.com` (DNS refused by the session's network policy) nor the third-party pages; everything below comes from **search-result summaries** of the official docs. Each is re-checked by the implementer or by Javier where marked.

| Assumption | Source (search result) | Checked when |
|---|---|---|
| Workers Free: 100,000 requests/day, reset 00:00 UTC; over it Cloudflare answers **error 1027** (no billing); 10 ms CPU per request | [Workers limits](https://developers.cloudflare.com/workers/platform/limits/), [errors](https://developers.cloudflare.com/workers/observability/errors/) | first deploy |
| D1 Free: 10 databases, **500 MB per database**, 5 GB per account, **5 M rows read and 100 k rows written per day**, since 2026-09-01 **queries fail** when over (no billing) until 00:00 UTC | [D1 limits](https://developers.cloudflare.com/d1/platform/limits/), [enforcement changelog](https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/), [pricing](https://developers.cloudflare.com/d1/platform/pricing/) | first publish |
| D1: SQL statement text ≤ 100 KB; **≤ 100 bound parameters**; row/string ≤ **2 MB** (an older copy said 1 MB); writing an indexed column costs **one extra row written** (the `PRIMARY KEY` on a `TEXT` column is an index, so an upsert ≈ 2 rows written) | same pages | — |
| D1 REST `POST /accounts/{account}/d1/database/{db}/query` takes `{"sql", "params"}` (params documented as an array of **strings**) or `{"batch": [{sql, params}, …]}`; answers `{"success", "errors", "messages", "result": [{"results": [row objects], "meta", "success"}]}`. `/raw` is the same with rows as arrays | [query](https://developers.cloudflare.com/api/resources/d1/subresources/database/methods/query/), [raw](https://developers.cloudflare.com/api/resources/d1/subresources/database/methods/raw/) | first publish |
| Cloudflare API rate limit: **1,200 requests per 5 minutes** per user/token (whether cumulative per user is disputed), over it **HTTP 429 for 5 minutes**; no separate D1 REST limit found | [API limits](https://developers.cloudflare.com/fundamentals/api/reference/limits/) | first publish |
| API token permission "Account · D1 · Edit" is **account-wide**: it cannot be limited to one database (resource-scoped D1 roles were announced as "coming", not found shipped) | [permissions](https://developers.cloudflare.com/fundamentals/api/reference/permissions/), [create token](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/), a [third-party note](https://byteiota.com/cloudflare-workers-granular-permissions-ci-agents/) | when Javier creates it (step 9.4) |
| Deploying a Worker with a D1 binding needs **Workers Scripts · Edit** only, no D1 permission | [Workers authorization](https://developers.cloudflare.com/workers/authorization/), [GitHub Actions guide](https://developers.cloudflare.com/workers/ci-cd/external-cicd/github-actions/) | first CI deploy |
| Workers Builds (Cloudflare's own Git integration) is free: 3,000 build minutes/month, one concurrent build | [Builds limits](https://developers.cloudflare.com/workers/ci-cd/builds/limits-and-pricing/) | only if the fallback of §5.2 is used |
| Netlify forwards the query string on a 200 rewrite to an external host, unchanged | [Netlify forum, proxy query string fix](https://answers.netlify.com/t/bug-fixed-proxy-did-not-pass-query-string-to-target/5082) | already true with Fly (sections work today) |
| Netlify caches a proxied response when the origin sends `Cache-Control` with `s-maxage`/`public` | [forum 1](https://answers.netlify.com/t/netlify-toml-proxy-redirect-and-cdn-cache/93385), [forum 2](https://answers.netlify.com/t/does-netlify-rewrite-proxy-feature-cache-requests/47232), [SWR blog](https://www.netlify.com/blog/swr-and-fine-grained-cache-control/) | stage 3 of §5.4 (`Cache-Status` header) |
| Netlify sends the **target's** `Host` to the proxied origin (needed by workers.dev routing). Inferred: Fly also routes by `Host` and the same rewrite works with it today. Netlify does **not** reliably send the original host | [forum](https://answers.netlify.com/t/how-to-get-original-host-header-when-proxying-request/674) | stage 3 |
| Netlify can sign proxied requests (`x-nf-sign`, HS256 JWS) | [Netlify rewrites](https://docs.netlify.com/manage/routing/redirects/rewrites-proxies/) | only if the optional hardening of §7.3 is chosen |
| `wrangler` and `workerd` are MIT/Apache-2.0 (from memory, not re-read) | the `cloudflare/workers-sdk` LICENSE files | T1 (implementer reads the LICENSE) |

**Not verified at all:** whether the Cache API works on `*.workers.dev` (docs disagree: not used by this plan); the HTTP status Cloudflare uses for error 1027; whether Workers Logs record request headers (logs are kept minimal, §7); exact dashboard labels in December 2026 (section 9 says what to do if a label differs); whether Netlify deploy previews cost credits on Javier's plan.

### 0.3 Risks

| Risk | Effect | Mitigation |
|---|---|---|
| **A card or upgrade prompt on a later screen** (D1, workers.dev subdomain, token, first deploy) | breaks the $0 rule | stop-and-ask rule in §9; fallback below |
| D1 token is account-wide (cannot be limited to one database) | a leak can read, write or delete **every** D1 database of the account | the account holds this one database only; the data is fully rebuilt by one publish (§7.2) |
| Hash poisoning: someone with the token writes a forged body keeping the old `hash`; `publish()` compares only hashes, so it would never rewrite that row | defaced page until the story drops out of the lists | recovery in §7.2 (empty the table, next publish rewrites everything); optional T11 |
| First publish ≈ 710 REST calls; limit 1,200 per 5 minutes | 429 → the stage fails `partial`, next cycle continues (rows already written are free) | fits once; T10 (batching) only if a 429 is seen |
| Daily caps (100 k requests, 5 M rows read) | site answers errors until 00:00 UTC (21:00 Santiago in summer) | Netlify edge cache in front (if confirmed), `/health` alert; no bill |
| Netlify proxy caching not confirmed | each visit is a Worker request | measured in stage 3; 100 k/day is ~70 requests a minute all day |
| Fly may already be dead (trial, Neon refusing) | "roll back to Fly" may not exist | rollback is to the previous Worker version or a revert of `netlify.toml` (§5.5) |

**Fallback if any Cloudflare screen asks for a card:** stop; design A breaks. The candidate then is Task 33's design B (Render Free, live API on Neon), whose own card policy is disputed and must be checked first, or keeping the site down until the Neon reset with the existing Fly app if it still runs. Nothing in this plan is spent before that check, except T1 to T3, which are local code and tests.

### 0.4 Decisions this plan takes (Javier may overrule)

1. **One file of plain JavaScript** (`cloudflare/worker.js`, ES module, `// @ts-check` with JSDoc, about 150 lines). No build step, no TypeScript toolchain, nothing Javier has to install; `wrangler` uploads it as it is.
2. **Tests with Node's built-in runner and `node:sqlite`** (Node 22, already used by the front end), not `vitest` with `@cloudflare/vitest-pool-workers`. The Worker uses only `Request`, `Response`, `URL` and one D1 statement, all of which run on Node; `node:sqlite` executes the real SQL against the real schema. Zero test dependencies; the pool-workers package pins vitest majors and pulls `workerd`, too much for 150 lines. The one runtime check that needs `workerd` is a single `wrangler dev` smoke run (T3).
3. **Deploy from GitHub Actions with a second, separate token** (`CLOUDFLARE_DEPLOY_TOKEN`, Workers Scripts · Edit). This is a **fourth secret** beyond the three of the brief: deploying cannot use the D1 token (it lacks the permission) and the D1 token must not gain deploy rights (it sits in the job that parses third-party feeds). Fallback if Javier prefers no fourth secret: Workers Builds (§5.2).
4. **The staleness signal is a header** (`X-Snapshot-Published`), not a field added to the JSON and not `Age` (`Age` has cache semantics: a Netlify edge would treat a response with `Age` above `s-maxage` as already stale).
5. **`/read` answers 404 "reader mode is paused"**, and a small front-end change hides the "Read here" link (T6). The Worker never echoes a URL from the query string.

## 1. The Worker's contract

The Worker answers under the API's own paths (Netlify strips `/api`). Only `GET`. Every answer is JSON with `Content-Type: application/json` (FastAPI's exact value, no charset) except `/robots.txt`.

### 1.1 Routes

| Request | Row(s) read | 200 body | Other answers |
|---|---|---|---|
| `GET /digest?section=&sort=` | `list:digest:{section}:{sort}` + `meta:published` | the row's body as stored (no parse) | 422 bad `section`/`sort`; 503 row missing |
| `GET /stories?section=&sort=` | `list:stories:{section}:trend` + meta | same | 422 bad params; `sort=recent` → **404** `{"detail":"Not Found"}` (not published; the front end never asks it; documented divergence) |
| `GET /stories/{id}?lang=` | `story:{id}:{lang}` + meta | same | 422 bad id or lang; 404 `{"detail":"story not found"}` when the row is missing but a snapshot exists (old links: FastAPI would answer 200 for an existing unlisted story: documented divergence) |
| `GET /sources?limit=&offset=` | `sources` + meta | `{"sources": all[offset:offset+limit], "total", "limit", "offset"}` (the only route that parses its row; 138 sources, a few kB) | 422 bad params; 503 row missing |
| `GET /read?url=` | none | — | 404 `{"detail":"reader mode is paused"}` |
| `GET /health` | `meta:published` | `{"status":"ok","published_at":"…","age_s":N}` | 503 with `status` `stale` (age > 9 h), `empty` (no stamp) or `unavailable` (D1 error) |
| `GET /robots.txt` | none | `User-agent: *` / `Disallow: /` (text/plain) | — |
| `POST /sources/opml` and any other method on a known path | none | — | 405 `{"detail":"Method Not Allowed"}`, `Allow: GET` (Netlify already answers 404 for `/api/sources/opml` before the rewrite) |
| any other path (`/`, `/openapi.json`, `/docs`, `/stories/1/`) | none | — | 404 `{"detail":"Not Found"}` (FastAPI's own text) |

Defaults as in FastAPI: `section=world`, `sort=trend`, `lang=en`, `limit=100`, `offset=0`. Unknown parameters are ignored. A repeated parameter takes the **last** value (Starlette's behaviour; `URLSearchParams.get` returns the first, so the Worker uses `getAll(name).at(-1)`).

### 1.2 Validation (422, FastAPI's shape)

Body `{"detail":[{"type", "loc", "msg", "input", "ctx"?}]}`, one entry per bad parameter, in FastAPI's order (path, then query in signature order).

| Parameter | Valid | `type` when not | `loc` |
|---|---|---|---|
| `section` | `world chile business tech health screen sport` | `literal_error` | `["query","section"]` |
| `sort` | `trend recent` | `literal_error` | `["query","sort"]` |
| `lang` | `en es` | `literal_error` | `["query","lang"]` |
| `story_id` | integer 1 to 2³¹−1 | `int_parsing`, `greater_than_equal`, `less_than_equal` | `["path","story_id"]` |
| `limit` | integer 1 to 500 | same three | `["query","limit"]` |
| `offset` | integer ≥ 0 | `int_parsing`, `greater_than_equal` | `["query","offset"]` |

What pydantic accepts as an integer from text (`"05"`, `"+5"`, `" 5"`, `"5.0"`, `"1_000"`) is **not guessed here**: the conformance test (§2.3) asks FastAPI for each of these and the Worker must answer the same status. The story key uses the parsed number (`/stories/05` reads `story:5:en`). The front end checks only the status and `detail`, so `msg` and `ctx` are copied from FastAPI's text where cheap and are not part of the conformance comparison.

### 1.3 Reading D1

One statement per request: `SELECT key, body FROM snapshots WHERE key IN (?1, ?2)` with the route's key and `meta:published` (2 rows read). The SQL is a module constant; the Worker contains no other SQL (a test greps the file for `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, `ALTER`, `PRAGMA`).

| D1 state | Answer |
|---|---|
| route row present | 200 with the row, whether or not the stamp exists (a first publish stopped `partial` still serves what it wrote; story pages are written before lists) |
| row missing, no stamp | 503 `{"detail":"snapshot not published yet"}`, `Retry-After: 300` |
| row missing, stamp present | story: 404 `story not found`; list or `sources`: 503 `{"detail":"snapshot incomplete"}` (should never happen: publish deletes only keys no list names, and story pages 7 days after the last list dropped them, §3.4) |
| the statement throws (table missing, daily cap, outage) | 503 `{"detail":"snapshot store unavailable"}`, `Retry-After: 300`; one `console.error` with the error's class name only |

503 rather than 404 for an empty or broken store: the front end then offers "retry" instead of "this page does not exist".

### 1.4 Headers on every answer

| Header | Value |
|---|---|
| `Content-Type` | `application/json` (`text/plain; charset=utf-8` for robots) |
| `Cache-Control` | 200 lists, stories, sources: `public, max-age=60, s-maxage=600`. 404 and 422: `public, max-age=60, s-maxage=300` (absorbs scans; a story published later shows within 5 min). 503, 405, `/health`: `no-store` |
| `Netlify-Vary` | `query`, on every answer: the whole query string is part of Netlify's cache key, so one section's list cannot be served for another (Task 36). Source: Netlify's [cache key variations](https://www.netlify.com/blog/netlify-cache-key-variations/) post and [caching guide](https://www.netlify.com/knowledge-base/how-to-control-cdn-caching-on-netlify/), read **only as search-result summaries** (the sites are blocked from the sandbox): **unverified** on a real proxied answer; the two-section check of §5.4 is what verifies it |
| `X-Snapshot-Published` | the stamp, when it exists (ISO 8601, UTC) |
| `X-Content-Type-Options` | `nosniff` |
| `X-Robots-Tag` | `noindex` |
| `Referrer-Policy` | `no-referrer` |
| `Content-Security-Policy` | `default-src 'none'; frame-ancestors 'none'` (a JSON answer needs nothing; the site's CSP stays in `frontend/public/_headers`) |

No CORS headers: the browser only reaches the Worker through Netlify, same origin. No `Age`, no `Set-Cookie`, no `Server-Timing`.

Why 600 s at the edge: snapshots change at most every 90 minutes; a 10-minute delay after a publish is invisible, and every cached answer is a Worker request saved. `max-age=60` keeps a browser from holding an old list across a long session.

### 1.5 Staleness in the front end (separate task, needs Javier and `DESIGN.md`)

`api.ts` reads `X-Snapshot-Published` on list answers; when it is older than **9 hours** (7 quiet hours + 90-minute cadence + slack) the Digest shows one line: "News last updated N hours ago" / "Noticias actualizadas por última vez hace N horas". No banner below that age. Computed from the stamp and the browser's clock, so an edge-cached answer still gives the right age. This is a front-end change (T7), blocked on Javier's answer and on `DESIGN.md` first.

## 2. Code layout and tests

```
cloudflare/
  worker.js            # the Worker, ~150 lines, plain JS, // @ts-check
  wrangler.toml        # no account id; database_id is a placeholder replaced at deploy time
  package.json         # "private", devDependencies: wrangler (exact version) only; scripts: test, dev
  package-lock.json
  test/
    worker.test.mjs    # node --test: contract, validation, D1 states, headers, no-write grep
    d1.mjs             # a D1-like adapter over node:sqlite (prepare/bind/all/first) + a throwing one
    conformance.mjs    # reads a fixture file, runs every case through worker.js, prints results
    seed-local.mjs     # writes a fixture's rows into the local D1 of `wrangler dev`
```

### 2.1 `wrangler.toml`

```toml
name = "now-api"
main = "worker.js"
compatibility_date = "<the date T1 is written>"
workers_dev = true
preview_urls = false

[[d1_databases]]
binding = "DB"
database_name = "now-snapshots"
database_id = "__D1_DATABASE_ID__"   # replaced from a secret by the deploy workflow; never committed

[observability]
enabled = true          # only the Worker's own console.error lines matter; see §7
```

Whether `wrangler dev` accepts the placeholder id for a local database is checked in T3 (expected: local D1 is keyed by binding and the id is only used remotely). The account id is never in the file: the workflow sets `CLOUDFLARE_ACCOUNT_ID` in the environment, which also spares `wrangler` a memberships lookup the token could not do.

### 2.2 Unit tests (T1)

`node --test cloudflare/test` against `node:sqlite` with `publish.py`'s exact `SCHEMA` (copied into the test as a string and asserted equal to the Python constant by a tiny pytest, so the two cannot drift). Cases: each route with and without parameters; every 422 row of §1.2; repeated parameters; the four D1 states of §1.3; headers of §1.4 on 200, 404, 422, 503; `/sources` slicing at the edges (offset 0, 137, 138, 1000; limit 1, 500); `HEAD` and `POST` → 405; unknown path → 404; the no-write grep; a body with non-ASCII text served byte-identical to the stored row.

### 2.3 Conformance test against FastAPI (T2)

The point: catch drift between `api.py` and the Worker for the same data.

1. A pytest, `backend/tests/test_worker_conformance.py`, seeds the test database with the existing synthetic fixtures (stories in several sections, a Spanish summary, an unlisted story, non-ASCII titles), builds the snapshot with `build_snapshots(engine, registry, at)` under a frozen clock, and asks the **FastAPI app** (`create_app(..., now=lambda: at)`) every case below.
2. It writes one JSON fixture to a temp directory: the rows, and for each case the request and FastAPI's status and body.
3. It runs `node cloudflare/test/conformance.mjs <fixture>` (subprocess), which serves each request from `worker.js` over `node:sqlite` loaded with the rows and prints the Worker's status and body.
4. Python compares: **status equal**; for 200, bodies **equal as parsed JSON** (key order differs by design, `score` equal because the clock is frozen); for 422, `[(type, loc, input)]` equal; for 404/405, `detail` equal. Known divergences are listed in the test, each with its reason (`/stories?sort=recent`, an existing story outside the lists, `/read`, `/sources/opml`); anything else that differs fails.

Cases: the 21 published lists through the front end's own addresses (`listPath` in `api.ts`: defaults omitted), every listed story in `en` and `es`, a missing id, ids `0`, `-1`, `2147483648`, `abc`, `05`, `+5`, `%205`, `5.0`, `1_000`; `section=moon`, `sort=hot`, `lang=fr`, a repeated `section`; `/sources` with no parameters, `limit=500&offset=0`, `limit=50&offset=100`, `offset=1000`, `limit=0`, `limit=501`, `offset=-1`, `limit=abc`; unknown path.

The test needs Node ≥ 22 in the backend CI job: add `actions/setup-node@v7` (already used by the frontend job) before `make check`. When `node` is missing locally the test **skips with a message**; on CI (`CI=true`) a missing `node` **fails**. `make check` runs it; nothing new for Javier.

## 3. Deployment

### 3.1 Files

| File | Change |
|---|---|
| `cloudflare/*` | new (§2) |
| `.github/workflows/cloudflare-worker.yml` | new: `workflow_dispatch` and `push` to `main` with `paths: cloudflare/**`; `environment: production`; `permissions: contents: read`; checkout without credentials; `setup-node`; `npm ci` in `cloudflare/` (wrangler pinned by the lock file, no third-party action); `node --test`; replace `__D1_DATABASE_ID__` from `secrets.CLOUDFLARE_D1_DATABASE_ID` in a copy of the config (`sed` into `$RUNNER_TEMP`, deploy with `--config`); `npx wrangler deploy` with `CLOUDFLARE_API_TOKEN: secrets.CLOUDFLARE_DEPLOY_TOKEN`, `CLOUDFLARE_ACCOUNT_ID: secrets.CLOUDFLARE_ACCOUNT_ID`; then a smoke step: `curl -s https://now-api.<subdomain>.workers.dev/health` printing status and body (the URL is read from wrangler's output) |
| `.github/workflows/ci.yml` | backend job: `setup-node` for the conformance test; new `cloudflare` job: `npm ci && npm test` in `cloudflare/` |
| `.github/workflows/worker.yml` | unchanged (it never references the deploy token, so the job does not receive it: GitHub only passes secrets a step names) |
| `netlify.toml` | the `/api/*` rule's `to` becomes `https://now-api.<subdomain>.workers.dev/:splat`; comment updated; the `/api/sources/opml` 404 rule stays |
| `frontend/` | T6 (hide "Read here"), T7 (staleness line) |
| `fly.toml`, `backend/Dockerfile` | `fly.toml` removed in T9 after Fly is destroyed; the Dockerfile stays (local use, CI image job) |
| `docs/deployment.md`, `docs/architecture.md`, `CLAUDE.md`, `docs/HANDOFF.md`, ledger | Cloudflare section, topology, status |

The subdomain is public once the Worker answers and will be in `netlify.toml`; it is not a secret. The account id, database id and tokens never enter the repository.

### 3.2 Fallback: Workers Builds instead of a fourth secret

If Javier prefers not to create the deploy token: in the Cloudflare dashboard he connects the repository to the Worker (Workers Builds: installs Cloudflare's GitHub app on `newsofworld`, root directory `cloudflare`, deploy command `npx wrangler deploy`, non-production branch builds **off**). Cost: the app gets read access to the repository and posts commit statuses, the database id must then live in `wrangler.toml` (a Builds environment variable cannot rewrite the file without a custom build command), and the configuration lives in a dashboard nobody can review in a pull request. Not recommended; listed so the choice is his.

### 3.3 Neon and D1 budgets (from Task 33, unchanged)

**Correction (Task 36):** with hourly cycles the 90-minute setting publishes every second cycle, that is every two hours: about 9 publishes a day outside the quiet hours (about 12 with extra scheduled runs), not 16. At 5.3 MB each that is about 1.4 to 1.9 GB a month, so Neon is about 2.2 to 2.6 GB with the worker (computed, not measured). The figures below were estimated for 16.

Publish every 90 min ≈ 1.9 GB/month of Neon transfer + worker 0.74 GB ≈ 2.6 GB of 5 GB. D1 writes ≈ 16 publishes/day × ~200 changed rows × 2 (index) ≈ 6.4 k of 100 k/day; first publish ≈ 1.4 k. D1 reads ≈ 2 per request + ~706 per publish (`SELECT key, hash`): even 100 k requests are 200 k of 5 M. Storage ≈ 5 MB of bodies.

### 3.4 How long a story page stays (Task 36)

A page that no list points to any more is **kept for 7 days**, so shared links, bookmarks and open tabs keep working. `publish.py` marks it (`hash` = `gone`, `updated_at` = the time it was found dropped) and deletes it 7 days after that mark. No schema change and no extra Neon read. The count cannot start from the old `updated_at`: an unchanged row is never rewritten, so a page listed for weeks would be deleted the moment it dropped out. A page listed again is rewritten and stops counting. A kept page is frozen as it was when last listed, and may show a story that retention or a merge has since removed from Neon.

**Takedown:** when a source leaves the published source list (removed from the registry **and** purged), every story page that names it is deleted in the next publish, before any write and even in a `partial` one. To remove one page by hand (a request about a single article, or an article removed with SQL): `DELETE FROM snapshots WHERE key IN ('story:ID:en', 'story:ID:es');` in the D1 console (if the story is still listed, fix Neon first or the next publish writes it again).

**Storage estimate (computed from the synthetic bench of Task 33 §9, not measured):** 3.19 MB for about 342 stories in two languages, about 9 KB per story. If every publish dropped all 342 pages of the one before (12 publishes a day for 7 days) there would be about 29,000 kept stories, about 270 MB of the 500 MB per database; with 150 new stories per publish and 9 publishes a day, about 90 MB. Real pages may be bigger than the bench's: check `SELECT count(*), sum(length(body)) FROM snapshots;` one week after the first publish. D1 rows: at most about 1.4 M read a day (two scans of the table per publish) of 5 M, and on the order of 10 k written of 100 k.

## 4. Order of work and who does it

Sizes: S ≤ 2 h of agent work, M ≤ half a day, L more. Sonnet implements, Haiku runs the verification commands and reports their output, Opus reviews.

| # | Task | Size | Agent | Depends on | Blocked on Javier? |
|---|---|---|---|---|---|
| T1 | `cloudflare/worker.js`, `wrangler.toml`, `package.json` + lock, unit tests (§2.2), TDD | M | Sonnet | — | no |
| T2 | Conformance test (§2.3) + `setup-node` in the backend CI job + `cloudflare` CI job | M | Sonnet | T1 | no |
| T3 | `wrangler dev` smoke with local D1 seeded from the conformance fixture (`seed-local.mjs`); confirms the placeholder id and `workerd` behave like Node | S | Sonnet | T2 | no |
| V1 | Verify T1 to T3: `make check`, `cd cloudflare && npm test`, `cd frontend && npm test`, gitleaks green; quote outputs | S | Haiku | T3 | no |
| T4 | Deploy workflow (§3.1) | S | Sonnet | T1 | no (writing); running it needs J1 |
| R1 | Opus review of T1 to T4 (contract vs `api.ts`, security §7, workflow permissions) and fixes | M | Opus reviews, Sonnet fixes | V1, T4 | no |
| J1 | **Javier: section 9** (subdomain, D1, two tokens, four secrets) | S for him | Javier | — | **yes** |
| — | Merge T1 to T4 into `main` (asks "Si, merge" first) | — | Sonnet | R1, Javier's OK | **yes** |
| DP | Run the deploy workflow; read the smoke step (`/health` → 503 `empty` is the expected pass before any publish) | S | Sonnet (via `gh workflow run`), or Javier clicks Run | merge, J1 | J1 |
| T5 | First publish procedure (§5.3) | S | Sonnet + Javier | DP, **2027-01-01 reset** | yes (cron on) |
| T6 | Front end: hide "Read here" when `VITE_READER=off` (set in `netlify.toml` build env); `DESIGN.md` note | S | Sonnet | — | Javier confirms reader paused (Task 33 Q3) |
|  | *Known user-visible gap until T6:* `/read` answers 404, so `pages/Reader.tsx` shows a failure with a "try again" button that cannot succeed. Not fixed in the Opus-review fixes on purpose (the front end waits for Javier). | | | | | |
| T7 | Front end: staleness line (§1.5), `DESIGN.md` first | S | Sonnet | T1 | yes (wording and threshold) |
| T8 | Netlify rewrite switch + docs (§5.4) | S | Sonnet | T5 green | merge OK |
| V2 | Verify the switch from Javier's terminal output (curl list of §5.4) | S | Haiku reads, Javier runs | T8 | yes |
| T9 | After 7 green days: Javier destroys Fly; `fly.toml` and Fly docs removed | S | Javier + Sonnet | V2 | yes |
| T10 | (only if a 429 is ever seen) batch the upserts in `publish.py` with `{"batch": [...]}`, ≤ 20 per request | S | Sonnet | — | no |
| T11 | (optional) recovery for hash poisoning: a weekly full rewrite, or a `wipe` switch | S | Sonnet | — | Javier decides |
| R2 | Opus review of the whole branch before each merge (CLAUDE.md) | S | Opus | each merge | no |

Total: 11 implementation tasks (T1 to T11, of which T10 and T11 are conditional), 2 verifications, 2 reviews, 1 block for Javier (J1) plus his confirmations. Estimated code: worker ~150 lines, tests ~350, workflow ~50, conformance ~150 Python + ~40 JS.

## 5. Cutover

### 5.1 Stage 0 (now to 31 December): build and deploy empty

T1 to T4, review, merge, J1, DP. The Worker runs on `workers.dev` with an empty table; `/health` says `empty` (503). Nothing visible changes for visitors (Netlify still points at Fly). Adding the D1 secrets turns the publish stage on: while Neon refuses (over quota) the cycle fails before it reaches publish, as it does today. If the cron is paused (Task 33 §5 step 1), nothing runs at all.

**Correction (2026-12-22):** Neon was still answering and worker cycles were completing, so adding the three D1 secrets would start publishing at once. `CLOUDFLARE_D1_TOKEN` is therefore added on 2027-01-01, not before; the Worker was deployed with the other three secrets.

### 5.2 Why not publish before the reset

Publishing reads Neon (~5.3 MB); Neon is suspended until 2027-01-01 00:00 UTC. A synthetic seed into the real D1 is not worth a token in the sandbox: T3 already proves the Worker on `workerd` with realistic rows.

### 5.3 Stage 1 (1 January): the first real publish

1. Before: the assistant reads `data_transfer_bytes` of project `royal-night-50608459` with the Neon connector (`describe_project`) and notes the time. The value rolls up about a minute past each hour.
2. Javier turns the cron back on in cron-job.org (or the assistant runs `gh workflow run worker.yml` with `force` outside quiet hours). No cadence override is needed: with no `meta:published` the first publish is always due. To force a later one: repository variable `NOW_PUBLISH_EVERY_MIN=0`, one cycle, then delete the variable (0 is accepted by `config.py`).
3. Read the cycle's report (`gh run view <id> --log`): `published` should say about 700 written, 0 deleted, and no `publish: stopped`; a `PublishError … HTTP 429` means T10.
4. After: Neon again; the difference should be about the cycle (~1.4 MB) + ~5.3 MB. Record the real number in Task 33 §9.
5. Rows in D1: Javier, in the D1 console (step 9.8), runs `SELECT count(*), sum(length(body)) FROM snapshots;` and says only "about 700 rows" (a count is not secret).
6. The deploy workflow's smoke step re-run (or Javier opens `https://now-api.<subdomain>.workers.dev/health` and `/digest`): `ok`, JSON with stories.

### 5.4 Stage 2: switch Netlify

1. T8 opens a branch with the new `to`. If Javier's Netlify plan gives free deploy previews, check the preview's `/api/digest` first; if not, merge directly (a production deploy is 15 credits on credit plans).
2. Javier runs, and pastes the output (no secret in it):
   ```bash
   curl -s https://now-newsofworld.netlify.app/api/health
   curl -s -D - -o /dev/null "https://now-newsofworld.netlify.app/api/digest?section=chile" | grep -iE "^(HTTP|cache-control|netlify-vary|x-snapshot-published|cache-status|age)"
   curl -s -D - -o /dev/null "https://now-newsofworld.netlify.app/api/digest?section=chile" | grep -iE "^(cache-status|age)"   # second call: a Netlify hit?
   # two sections must give two different lists (first chile, so a shared cache entry would show)
   for s in chile tech; do curl -s "https://now-newsofworld.netlify.app/api/digest?section=$s" | sha256sum; done
   curl -s -o /dev/null -w "%{http_code}\n" https://now-newsofworld.netlify.app/api/stories/abc   # 422
   curl -s -o /dev/null -w "%{http_code}\n" -X POST -H "Content-Type: text/xml" --data '<opml/>' https://now-newsofworld.netlify.app/api/sources/opml   # 404 from Netlify
   ```
   **The two hashes must differ** (unless both lists are empty). If they are equal, roll back (§5.5): Netlify is ignoring the query string despite `Netlify-Vary`. The requests are GET on purpose: `curl -sI` sends HEAD, which the Worker refuses with 405 (Task 36). Uptime monitors must use GET too.

   The second `curl` tells whether Netlify caches proxied answers (`Cache-Status` naming Netlify Edge with `hit`). If not, the plan still works; only the abuse margin is smaller.
3. Javier opens the site and reads a story in Spanish.

### 5.5 Rollback

| What broke | Undo |
|---|---|
| The switch (site empty or errors) | `git revert` of the `netlify.toml` commit on `main` (Netlify rebuilds; points back at Fly). Useful only while Fly is alive: check `https://newsofworld-api.fly.dev/digest` first |
| A Worker release | Cloudflare dashboard, the Worker, Deployments, roll back to the previous version (Javier), or revert the commit under `cloudflare/` (the workflow redeploys), or Actions > cloudflare-deploy > Run workflow > action: rollback (`wrangler rollback`, see `cloudflare/README.md`) |
| Bad data in D1 | empty the table in the D1 console (`DELETE FROM snapshots;`) and force one publish (§5.3 step 2): everything is rewritten from Neon |
| Cloudflare itself unusable | revert to Fly if alive; otherwise the site waits; Neon and the worker are unaffected |

Fly stays until stage 2 has served real data for **7 days** with `/health` green; then T9.

### 5.6 Monitoring (all free)

| What | Where | Who |
|---|---|---|
| Snapshot age and D1 reachability | a cron-job.org job (Javier already uses it): `GET https://now-newsofworld.netlify.app/api/health` every hour, **failure e-mail on**; 503 = stale > 9 h, empty or D1 down | Javier sets it once (step 9.10) |
| Publish result per cycle | the worker run's report (`published`, `skipped`), red run on D1 failure | assistant, `gh run view` |
| Neon transfer | `describe_project` → `data_transfer_bytes` | assistant, weekly |
| Worker requests and errors per day, D1 rows read/written | Cloudflare dashboard, the Worker's Metrics; the database's Metrics | Javier, if he wants; the assistant cannot open it |

### 5.7 Abuse and limits

At 100 k requests in a UTC day the Worker answers error 1027 until 00:00 UTC; the front end shows "could not load, try again"; nothing is billed. Each Netlify edge hit (if caching is confirmed) is a request the Worker never sees, but anyone can call `*.workers.dev` directly and bypass Netlify: the quota can be burnt on purpose, and the outcome is the same one-day outage, not a bill. Optional hardening (§7.3) closes that.

Accepted risks (Opus review, 2026-12-20): **unknown query parameters bypass the edge caches** (the Worker ignores them when answering, but Cloudflare keys on the full URL and Netlify is told to with `Netlify-Vary: query`, so `?x=1`, `?x=2`… each reach the Worker), and **`/health` is `no-store`** by design, so every call reaches the Worker. Both cost only Worker requests from the 100 k/day quota (the one-day outage above, no bill). Ignoring unknown parameters in the cache key, if the platforms allow it, is not done: no code change for this. Netlify bandwidth on credit plans is counted whether or not the edge caches: that is an existing Netlify risk, unchanged by this plan.

## 6. Content and policy invariants

- The Worker serves only rows `publish.py` wrote, which are the API's own answers: no third-party text beyond what the API already serves; no reader mode.
- No snapshot, fixture with real data or D1 export ever enters git (the conformance fixture is synthetic and written to a temp directory).
- Claims, citations and the "distinct sources" count are unchanged: they are in the stored bodies.

## 7. Security

### 7.1 What each credential can do

| Secret | Permission | Lives in | If it leaks |
|---|---|---|---|
| `CLOUDFLARE_D1_TOKEN` | Account · D1 · Edit | GitHub `production` environment; read by the worker job only | read, write, **delete any D1 database of the account**, create databases; cannot touch Workers, DNS or billing. Revoke in the dashboard, create a new one, replace the secret |
| `CLOUDFLARE_DEPLOY_TOKEN` | Account · Workers Scripts · Edit | same environment, read by the deploy workflow only | replace the Worker's code (serve anything under the site's `/api`). Revoke and redeploy from `main` |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_DATABASE_ID` | identifiers, not credentials | same environment | useless without a token; kept out of the repository on principle |

Both tokens: no IP filter (Actions addresses change), an **expiry of one year** that Javier notes in his calendar (an expired D1 token turns cycles red; an expired deploy token only blocks deploys). The `production` environment is restricted to `main`, so a branch with an edited workflow cannot read them.

### 7.2 Rules for the code

- The Worker holds no secret: it reaches D1 through the binding. It never reads, logs or forwards `Authorization` or any request header; it logs only `console.error(err.constructor.name)` on a D1 failure. No request URL, no query string in its own logs.
- `publish.py` already never puts the token, the URL or the response in an error (tested). The deploy workflow never echoes secrets (GitHub masks them; `set -x` is not used).
- The Worker is **read-only by code, not by permission**: D1 bindings have no read-only mode that this plan could verify. The grep test of §1.3 guards it.
- Hash poisoning recovery: `DELETE FROM snapshots;` in the console and one forced publish (§5.5). T11 can automate it if Javier wants.
- Headers of §1.4; the site's CSP stays in `frontend/public/_headers` (it does not apply to proxied answers, which is why the Worker sets its own minimal one). `connect-src 'self'` already covers `/api`, so the CSP does not change.
- `robots`: the Worker answers `Disallow: /` on `workers.dev` and sends `X-Robots-Tag: noindex` on every answer, so neither the Worker host nor `/api/*` gets indexed. The site's own `robots.txt` (none today) is out of scope.

### 7.3 Optional hardening (not in the base plan)

Netlify can sign every proxied request (`signed = "NETLIFY_PROXY_SECRET"` on the rule; header `x-nf-sign`, HS256 JWS). The Worker would reject unsigned requests, so direct calls to `workers.dev` stop counting against the 100 k. Cost: a shared secret in two dashboards (Netlify environment variable and a Worker secret), ~30 lines of HMAC checking, and one more thing for Javier to rotate. Worth it only if the quota is ever burnt.

## 8. What is not in this plan

The slimming migration (Task 33 step 2), retention on, the section measurement query, Phase 2, reader mode in the Worker (a security review of its own), moving the static site off Netlify (Task 33 Q4).

## 9. Pasos de Javier (en español)

**Antes de empezar.** La cuenta de Cloudflare ya está creada y no pidió tarjeta. Haz estos pasos en tu computador, con calma; cada uno dice dónde hacer clic. Si un botón tiene un nombre un poco distinto, busca el más parecido; si no lo encuentras, **para y pregúntame**.

**Regla de parada (vale para todos los pasos).** Si en cualquier pantalla aparece **tarjeta, método de pago, "Add payment method", "Upgrade", "Workers Paid", "Purchase" o un precio**: no hagas clic, cierra esa pestaña y avísame con una frase ("me pidió tarjeta en el paso N"). El plan es de costo cero; si algo pide pago, el plan cambia, no tu bolsillo.

**Nunca pegues en el chat (ni en capturas):** los dos tokens, el Account ID, el Database ID, ni el comando `curl` de prueba que Cloudflare muestra después de crear un token (lleva el token adentro). Esos valores solo se copian de Cloudflare y se pegan en GitHub, en el mismo momento, sin guardarlos en notas ni archivos.

1. **Entrar.** Abre https://dash.cloudflare.com e inicia sesión.

2. **Elegir el subdominio `workers.dev`** (es gratis y público; será parte de la dirección de la API).
   - Menú izquierdo: **Compute (Workers)** → **Workers & Pages** (en algunas versiones se llama solo "Workers & Pages").
   - Si te pide elegir un subdominio ("Set up your subdomain" o similar), escribe `newsofworld`. Si está tomado, prueba `newsofworld-now`. Ese nombre **sí** me lo puedes decir: no es secreto, quedará en `netlify.toml`.
   - Si te ofrece un plan, elige **Free**. Si no pide nada, sigue.
   - No crees ningún Worker a mano: lo crea el despliegue automático.

3. **Crear la base de datos D1.**
   - Menú izquierdo: **Storage & Databases** → **D1 SQL Database** → botón **Create Database** (o "Create").
   - Nombre: `now-snapshots` (exacto).
   - Ubicación ("Location"), si la pregunta: **Eastern North America (ENAM)**, o "Automatic" si no aparece. Clic en **Create**.
   - Quedas en la página de la base. Ahí ves **Database ID** (un texto largo con guiones). No lo copies todavía: lo copiarás en el paso 7.

4. **Crear el token para escribir en D1** (lo usa el worker de GitHub para publicar).
   - Arriba a la derecha, el ícono de tu perfil → **My Profile** → pestaña **API Tokens** → **Create Token**.
   - Abajo: **Custom token** → **Get started**.
   - **Token name:** `now-publish-d1`.
   - **Permissions:** en las tres casillas elige `Account`, luego `D1`, luego `Edit`.
   - **Account Resources:** `Include` y tu cuenta.
   - **Client IP Address Filtering:** déjalo vacío.
   - **TTL:** fecha de término dentro de **un año**. Anota esa fecha en tu calendario ("renovar token D1 de NOW").
   - **Continue to summary** → **Create Token**.
   - Cloudflare muestra el token **una sola vez**. Deja esa pestaña abierta y ve al paso 7 para pegarlo en GitHub. No copies el comando `curl` de prueba.
   - Nota: Cloudflare no permite limitar este token a una sola base; por eso esta cuenta debe tener **solo** la base `now-snapshots`. No crees otras bases D1 en esta cuenta.

5. **Crear el token para desplegar el Worker** (lo usa solo el despliegue automático).
   - Igual que el paso 4: **My Profile** → **API Tokens** → **Create Token** → **Custom token** → **Get started**.
   - **Token name:** `now-deploy-worker`.
   - **Permissions:** `Account`, `Workers Scripts`, `Edit`. Nada más.
   - **Account Resources:** `Include` y tu cuenta. **IP:** vacío. **TTL:** un año (mismo recordatorio).
   - **Create Token**, deja la pestaña abierta para el paso 7.

6. **Ubicar el Account ID.**
   - Ve a **Workers & Pages** (menú izquierdo). En la columna derecha aparece **Account ID** con un botón para copiar. (También es el texto largo que aparece en la barra de direcciones justo después de `dash.cloudflare.com/`.)

7. **Guardar los cuatro secretos en GitHub.**
   - Abre https://github.com/XavierDevx/newsofworld → **Settings** → menú izquierdo **Environments** → **production**.
   - En **Environment secrets** → **Add environment secret**, cuatro veces. El nombre va exacto, en mayúsculas; el valor se copia desde Cloudflare y se pega directo:

     | Name | Valor (de dónde se copia) |
     |---|---|
     | `CLOUDFLARE_ACCOUNT_ID` | el Account ID del paso 6 |
     | `CLOUDFLARE_D1_DATABASE_ID` | el Database ID de la página de `now-snapshots` (paso 3) |
     | `CLOUDFLARE_D1_TOKEN` | el token `now-publish-d1` (paso 4) |
     | `CLOUDFLARE_DEPLOY_TOKEN` | el token `now-deploy-worker` (paso 5) |

   - Después de pegar cada uno, clic en **Add secret**. GitHub ya no te los mostrará: es normal.
   - Cierra las pestañas de Cloudflare donde se veían los tokens.

8. **Avisarme sin pegar ningún valor.** Escríbeme solo: "Listo: subdominio `<el nombre>`, base `now-snapshots` creada, cuatro secretos en production, nadie me pidió tarjeta." Yo lanzo el despliegue y leo el resultado en GitHub; si no puedo lanzarlo, te diré: **Actions** → **cloudflare-worker** → **Run workflow** → **Run workflow**.

9. **(1 de enero, después del reinicio de Neon) Contar las filas.** Cuando te avise que corrió la primera publicación: Cloudflare → **Storage & Databases** → **D1 SQL Database** → `now-snapshots` → pestaña **Console**. Escribe `SELECT count(*), sum(length(body)) FROM snapshots;` y **Execute**. Dime solo los dos números (no son secretos).

10. **(Después del cambio de Netlify) Alerta gratuita.** En cron-job.org, **Create cronjob**: URL `https://now-newsofworld.netlify.app/api/health`, cada hora, y activa **Notify me when execution fails** con tu correo. Si te llega un correo, avísame: significa que las noticias tienen más de 9 horas o que la base no responde.

11. **(Una semana después, solo cuando yo te lo pida) Apagar Fly.** En tu terminal: `fly apps destroy newsofworld-api`. Esto no lo hagas antes: Fly es el camino de vuelta mientras probamos.
