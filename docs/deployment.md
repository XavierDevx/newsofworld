# Deployment

Licence: CC BY-NC-SA 4.0 (documentation). Topology and reasons: [architecture.md](architecture.md).

**The accounts, keys and secrets are created by the project owner**, never by an agent. Everything below runs on your machine or in the three dashboards. Nothing secret is written in the repository.

Order matters: database, API (it runs the migrations), worker, front end.

**The public site is served from snapshots (Task 35).** The front end's `/api/*` goes to the Cloudflare Worker `https://now-api.newsofworld.workers.dev`, which answers from the D1 rows the worker cycle publishes; it does not reach the database. Its deployment is `.github/workflows/cloudflare-deploy.yml` and `cloudflare/README.md`, its secrets are listed in section 9 of `docs/tasks/task-35-cloudflare-worker.md`. Section 2 (Fly.io) stays for the rollback below and until Fly is retired.

## 0. What you need

- Accounts: [Neon](https://neon.tech), [Fly.io](https://fly.io) (with `flyctl` installed) and [Netlify](https://www.netlify.com).
- An LLM key: Gemini (Google AI Studio) or DeepSeek. For Gemini also **a current model name** from Google's model list: the project has no default on purpose, because Google retires models on a schedule.
- Check each service's current free allowance and whether it asks for a payment card before you start. They were not verified when this was written.

## 1. Database (Neon)

1. Create a project and a database. Choose the AWS region closest to the Fly region in `fly.toml` (`iad` is US East, so US East).
2. Copy the **direct** connection string (not the pooled one, the host without `-pooler`). The worker holds a PostgreSQL advisory lock across transactions, which needs a session; and psycopg's automatic prepared statements may not work behind a transaction-mode pooler (newer poolers may support them: not tested here, and the direct host avoids the question).
3. `postgres://` and `postgresql://` URLs are accepted as they come (the code selects the `psycopg` driver). Keep `?sslmode=require`.
4. The first migration runs `CREATE EXTENSION IF NOT EXISTS vector`. Neon allows `pgvector` for the project owner; if it refuses, enable the extension in the Neon console and run the deploy again.

Keep the string for steps 2 and 3; call it `DATABASE_URL`.

**If you use the Neon CLI** (`neon.ts` at the repository root declares the project's Postgres service; `neon deploy` and `neon env pull` write `.env.local`, which is git-ignored), it writes two variables: `DATABASE_URL`, the **pooled** string, and `DATABASE_URL_UNPOOLED`, the direct one. Use the **direct** one for Fly and for the GitHub secret. The code also protects against the mix-up: when both variables are set, `DATABASE_URL_UNPOOLED` wins (`now.db.url_from_env`), because the worker's advisory lock and the migrations need a session. Neon runs PostgreSQL 18 with `pgvector` 0.8.7 available; the project was checked for it (see the ledger).

## 2. API (Fly.io)

```bash
fly auth login
fly launch --no-deploy --copy-config --name <your-app-name>   # if the name in fly.toml is taken
fly secrets set DATABASE_URL='<the direct Neon URL>'
fly secrets set NOW_ADMIN_TOKEN="$(openssl rand -hex 32)"     # optional; without it POST /sources/opml is disabled
fly deploy --ha=false
```

`--ha=false` keeps one machine: by default a first deploy may create two, and the API's rate limiter keeps its counters in memory, so two machines would double every limit. `fly deploy` builds `backend/Dockerfile`, runs `alembic upgrade head` as the release command (a failed migration stops the deploy) and starts the API. If you changed the app name and want the site to read this API (section 4), use that host in `netlify.toml`.

Check:

```bash
curl -s https://<your-app-name>.fly.dev/digest
# {"stories":[],"end":true}   (empty until the worker has run)
```

Administrator calls (`POST /sources/opml`) go straight to this host, never through the site: the site's `/api/sources/opml` answers 404 on purpose (see architecture.md, rate limiting).

## 3. Worker (GitHub Actions)

First merge this work into `main`: scheduled workflows run from the default branch only, and the Run workflow button appears only once the file is there.

In the repository, Settings, Environments: create **`production`** and restrict it to the `main` branch (Deployment branches and tags). Put the secrets in that environment, so a branch with an edited workflow cannot read them. Then:

| Kind | Name | Value |
|---|---|---|
| Environment secret | `DATABASE_URL` | the direct Neon URL |
| Environment secret | `GEMINI_API_KEY` | the Gemini key (or `DEEPSEEK_API_KEY` for DeepSeek) |
| Repository variable | `NOW_LLM_PROVIDER` | `gemini` (default) or `deepseek` |
| Repository variable | `NOW_LLM_MODEL` | required for Gemini: a current model name |
| Repository variable | `NOW_EMBEDDER_REVISION` | the commit hash of `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` on Hugging Face (Files and versions, latest commit). Pins the model; empty means the head revision |
| Repository variable | `NOW_PRUNE` | `report` (default, counts what retention would delete), `delete` or `off`. Set `delete` only after reading a few cycles' `retention` numbers and after the API has been deployed with migration 0005 (Task 27) |
| Repository variable | `NOW_RETENTION` | days a story is kept by number of outlets, default `1:8,2:30,3:90` |

The worker installs from hashed locks (`backend/requirements-worker.txt`, `backend/requirements-torch.txt`); regenerate them with `backend/scripts/lock.sh` when `backend/pyproject.toml` changes, and review the diff.

Then Actions, `worker`, Run workflow. The last line of the log is a JSON report (`fetched`, `new_articles`, `new_stories`, `enriched`, `errors`). A feed that fails is listed and is routine, and so are a few stories whose summary failed (a rate limit, an output that did not validate): the report lists them as `enrich story N: <class>`. The run fails (exit 1) when a stage or the whole cycle fails, when every feed fails, or when **more than half** of the stories it tried to summarise failed (a dead key or a wrong model name fails all of them), and with exit 2 when a variable is missing (`DATABASE_URL`, the LLM key and so on; it says which). After that it runs every hour (at minute 17; GitHub may delay a scheduled run, and a cycle that is still running is never cut: the next one waits).

**Reading a cycle.** The report (last line of the log) also has `timings` (seconds per stage) and `skipped` (work left for the next cycle because the cycle deadline, `NOW_CYCLE_DEADLINE_S`, 38 minutes by default, came first). A non-empty `skipped` does not turn the run red: nothing is lost, but if it is non-empty cycle after cycle the pipeline is not keeping up (summaries or clustering are being left behind); see `docs/tasks/task-20-worker-timing.md`. The log also has a line at the start and end of every stage, and progress lines inside the long ones. `retention` in the report is what the retention rules deleted or, in the default `report` mode, would delete (`docs/tasks/task-24-retention.md`); deleting is off until the repository variable `NOW_PRUNE` is set to `delete` (Settings, Secrets and variables, Actions, Variables).

**If the schedule does not fire.** On 2026-12-09 no scheduled run happened in 16 hours (six slots), with the file on `main`, a public repository and no fork: GitHub does not guarantee scheduled runs, and a quiet repository is where it skips them most. The cheapest fix that needs no code is an outside clock that starts the same workflow through the API (the workflow already allows `workflow_dispatch`, and its `concurrency` group keeps two cycles from overlapping, so leaving the GitHub schedule on as a backup is harmless):

1. GitHub, Settings, Developer settings, Fine-grained tokens: a token for **this repository only**, permission **Actions: Read and write** and nothing else, with the longest expiry offered (put the date in your calendar: when it expires the clock fails silently).
2. A free cron service such as cron-job.org: a job every hour at minute 17 (or any minute; the workflow's own schedule also fires, so two cycles can start in one hour: the concurrency group and the advisory lock make the second wait or stop), `POST https://api.github.com/repos/XavierDevx/newsofworld/actions/workflows/worker.yml/dispatches`, headers `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, body `{"ref":"main"}`. Success is HTTP 204 with an empty body.
3. Try the call once by hand and look for the new run under Actions (event `workflow_dispatch`): `curl -sS -o /dev/null -w "%{http_code}\n" -X POST -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" -d '{"ref":"main"}' https://api.github.com/repos/XavierDevx/newsofworld/actions/workflows/worker.yml/dispatches`.

What the token can do if it leaks: start and cancel runs of this repository's workflows, which spends Actions minutes (free here, the repository is public) and Gemini requests. It cannot read the secrets, change the code or edit a workflow. The cron service holds it, so use a password and two-factor sign-in there. To change the frequency later, edit the job in the cron service; nothing in the repository changes.

The log is public in a public repository. The report holds counts and error classes; a failure prints the error class only, never a message with the database host or user.

## 4. Front end (Netlify)

New site from Git, this repository. **Set Project configuration, General, Visitor access, Project visibility to Public for this project:** an account whose team default is Private answers every request, the check below included, with a 401 and a Netlify login page. `netlify.toml` sets the build (`frontend`, `npm ci && npm run build`, publish `dist`), the `/api/*` rewrite to the API and the single-page fallback. `frontend/public/_headers` carries the CSP and the caching rules.

`netlify.toml` also sets `VITE_READER = "off"` in the build environment: the Worker has no reader mode, so the built site shows no "Read here" link and `/read` says reading is paused. Unset it (with the rewrite pointing at an API that has `/read`) to bring the reader back.

Check, replacing the host:

```bash
curl -s https://<site>/api/health                      # {"status":"ok","published_at":"…","age_s":N}
curl -sI "https://<site>/api/digest?section=chile" | grep -iE "^(HTTP|cache-control|x-snapshot-published|cache-status|age)"
curl -sI "https://<site>/api/digest?section=chile" | grep -iE "^(cache-status|age)"   # second call: a Netlify hit?
curl -s -o /dev/null -w "%{http_code}\n" https://<site>/api/stories/abc   # 422
curl -sI https://<site>/ | grep -i -E "content-security-policy|referrer-policy"
curl -sI https://<site>/sw.js | grep -i cache-control  # no-cache
curl -sI https://<site>/story/1 | head -1              # 200: the app's fallback
curl -s -o /dev/null -w "%{http_code}\n" -X POST -H "Content-Type: text/xml" --data '<opml/>' https://<site>/api/sources/opml   # 404 from Netlify
```

`x-snapshot-published` must be present on the list: the front end reads it to say the news is old (over 9 hours). `Cache-Status` naming Netlify Edge with `hit` on the second call means Netlify caches the proxied answers; if not, everything still works, each visit is a Worker request (100,000 a day free). Then open the site and read a story in Spanish.

A POST with no body or form content type gets Netlify's own `400 Bad request, missing form` (its form handler answers before the redirect rules); it never reaches the API either.

### Rolling back the switch to the Worker

| What broke | Undo |
|---|---|
| The switch (site empty or errors) | `git revert` of the `netlify.toml` commit on `main`: Netlify rebuilds, `/api` points at Fly again and `VITE_READER` is unset. Useful only while the Fly app answers: check `curl -s https://newsofworld-api.fly.dev/digest` first |
| A Worker release | Actions > `cloudflare-deploy` > Run workflow > `action: rollback`, or the Cloudflare dashboard (the Worker, Deployments), or revert the commit under `cloudflare/` (the workflow redeploys). See `cloudflare/README.md` |
| Bad data in D1 | in the D1 console `DELETE FROM snapshots;`, then force one publish (repository variable `NOW_PUBLISH_EVERY_MIN=0`, one worker run, delete the variable): everything is rewritten from the database |
| Cloudflare itself unusable | revert to Fly if it answers; otherwise the site waits. The database and the worker are unaffected |

Keep Fly until the Worker has served real data for 7 days with `/api/health` green. For monitoring, an hourly cron job on `GET https://<site>/api/health` with failure e-mail: 503 means the snapshot is older than 9 hours, missing, or D1 is down.

## 5. Secrets in the history

The repository is public. The `secrets` job of CI runs gitleaks (a pinned release, run directly, not the GitHub action, which scans only the commits of each push) over **all refs of the repository on every run**; keep it green. On 2026-12-09 it found nothing in 69 commits. If it ever reports a key, **rotate the key first**, then clean the history.

## Releasing a change that has a migration

Merging to `main` changes two things at once: the worker (its next scheduled run uses the new code) and the Netlify site (rebuilds). Neither applies a migration; the API does, as the Fly release command. A worker whose models have a column the database lacks fails its whole cycle. So, for a change with a migration: **deploy the API first** (`git checkout <branch> && fly deploy --ha=false`: the release command runs `alembic upgrade head` on Neon, and old code keeps working because the new columns are nullable), check `GET /digest` and `GET /digest?section=chile` (the second proves the new code is the one live: an old API answers it with the whole world, a new one with a possibly empty list), **then** merge to `main`.

**Rolling back a migration.** `alembic downgrade` of the last revision drops the columns, and a merged worker needs them, so roll back in the reverse order: revert the merge (the worker and the site return to the old code), wait for no run to be in progress, and only then `fly deploy --image <previous image>`; the extra nullable columns can stay in the database, old code ignores them. Dropping them is a separate, deliberate step.

## Operating

| Need | Command or place |
|---|---|
| Snapshot age and D1 reachability | `GET https://<site>/api/health` |
| Undo the switch to the Worker | section 4, "Rolling back the switch to the Worker" |
| API logs | `fly logs` |
| Roll back the API | `fly releases`, then `fly deploy --image <previous image>` |
| Stop the API | `fly scale count 0` |
| Pause ingestion | disable the `worker` workflow in Actions |
| Rotate a key | change the secret (`fly secrets set`, or GitHub) and run the worker once |

## Verified in the first real deployment (2026-12-09)

Run by Javier on the real services; the outputs were read, not assumed.

- **API on Fly and database on Neon:** `GET /digest` answers; `alembic upgrade head` ran against Neon as the release command, so the app's own connection and the direct (unpooled) URL work.
- **Rate limiting:** forged `X-Forwarded-For` values are ignored by Fly (30 x 404 then 429, repeated after the window). `NOW_TRUSTED_PROXY_HOPS=1` stays.
- **Worker in Actions:** one full cycle from the `production` environment: 15 feeds fetched, 545 articles, 490 stories, 27 summaries by Gemini (3 failed: one `ValueError`, two `HTTPStatusError`), torch CPU and the multilingual model installed and ran. The run was red because the exit policy counted a minority of failed summaries; fixed (exit 1 now needs a failed stage or cycle, all feeds down, or more than half of the attempted summaries failing).
- **Netlify:** the build with `base`/`publish` as written, the `/api` rewrite returning the API's JSON, the CSP and `Referrer-Policy`, `sw.js` as `no-cache`, the single-page fallback, and `POST /api/sources/opml` answering 404 from Netlify with no request reaching Fly.

## Not verified (treat as risk)

- **What Netlify forwards to Fly** (see architecture.md): the rate-limit check went straight to the Fly host, so the shared bucket behind the site is assumed, not observed.
- **Netlify's proxy time limit** (about 26 seconds, from memory) against the reader's 30 second deadline: a slow publisher may show Netlify's error instead of the API's own 502.
- **The topic of a story** (Business, Technology, Health, Film & TV, Sports; Task 13 and 14): the nearest of a few English and Spanish descriptions to the story's centroid, with an untuned minimum. Tests use the offline embedder, so they prove the mechanism and not the accuracy; a story can land in the wrong section or in none (then it is only in World). Measuring needs a hand-labelled sample of real stories. The Chile section needs both signals: the Chile contest (a story reads closer to Chilean than to foreign news) and at least half of its articles from Chilean outlets in the window; an unclassified story is only in World.
- **Clustering quality.** The threshold (0.78) has not been tuned (Task 6 needs hand-labelled data). The first run made 490 stories from 545 articles, so little merged; that is expected with few sources but is not a measurement. The model runs on real articles now, but it is pinned only as far as `NOW_EMBEDDER_REVISION` is set.
- **Supply chain.** The worker and the API image install from hashed locks, except torch: it comes from PyTorch's CPU index pinned by version only (the lock could not hash it). The pinned version installed in the first run, but its hash is not checked.
- **The Gemini adapter** ran live (27 of 30 summaries); the failures are logged by class only, so a rate limit (429) cannot be told from other provider errors. The DeepSeek adapter has only been tested with recorded responses.
- **The curated feed URLs:** 92 are registered. 15 of the first 16 answered from the runner; the other 76 (Task 13 and the sports feeds of Task 14) were checked only from Javier's computer and have never been fetched from the runner. `un-news` got a 404 on the runner although it answers 200 to a laptop with the worker's own User-Agent and Accept-Encoding; the cause is open (likely the runner's address range), and a similar share of the large Latin American and Spanish outlets may refuse GitHub's addresses. A failing feed is routine and does not turn the run red. One cycle spends at most 20 minutes fetching (`INGEST_BUDGET_S`); sources not reached are skipped, not failed, and wait for the next cycle.
- **Database growth.** Measured locally, an article costs about 5 KB with its vectors, so 92 feeds are roughly 7-20 MB a day (an estimate: the real volume per feed is not measured). Neon's free 0.5 GB would last 30-80 days and there is no retention policy yet; check the size in the Neon console after the first week.
- **The language bias of `quality`.** New entries are `medium` (weight 0.7 in the trend score) and the ten English general-news outlets are `high` (1.0), so the same story from a Spanish or Portuguese outlet ranks about 30 % lower in the World digest. The labels are unreviewed drafts; until Javier reviews them this is an accepted limit.
- **The Fly trial:** the organization had no payment method when the app was created; what happens when the trial ends has not been checked.
- Actions' scheduled runs can be delayed by minutes, and GitHub pauses scheduled workflows in a public repository after 60 days without repository activity.
- The reader sends the article URL in a query string, so it appears in Fly's request logs.
