# Deployment

Licence: CC BY-NC-SA 4.0 (documentation). Topology and reasons: [architecture.md](architecture.md).

**The accounts, keys and secrets are created by the project owner**, never by an agent. Everything below runs on your machine or in the three dashboards. Nothing secret is written in the repository.

Order matters: database, API (it runs the migrations), worker, front end.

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

`--ha=false` keeps one machine: by default a first deploy may create two, and the API's rate limiter keeps its counters in memory, so two machines would double every limit. `fly deploy` builds `backend/Dockerfile`, runs `alembic upgrade head` as the release command (a failed migration stops the deploy) and starts the API. If you changed the app name, change the host in `netlify.toml` to the same one.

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

Check, replacing the host:

```bash
curl -s https://<site>/api/digest                      # the same JSON as step 2
curl -sI https://<site>/ | grep -i -E "content-security-policy|referrer-policy"
curl -sI https://<site>/sw.js | grep -i cache-control  # no-cache
curl -sI https://<site>/story/1 | head -1              # 200: the app's fallback
curl -s -o /dev/null -w "%{http_code}\n" -X POST -H "Authorization: Bearer x" -H "Content-Type: text/xml" --data '<opml/>' https://<site>/api/sources/opml   # 404: the administrator endpoint is not on the site
```

A POST with no body or form content type gets Netlify's own `400 Bad request, missing form` (its form handler answers before the redirect rules); it never reaches the API either.

## 5. Secrets in the history

The repository is public. The `secrets` job of CI runs gitleaks (a pinned release, run directly, not the GitHub action, which scans only the commits of each push) over **all refs of the repository on every run**; keep it green. On 2026-12-09 it found nothing in 69 commits. If it ever reports a key, **rotate the key first**, then clean the history.

## Releasing a change that has a migration

Merging to `main` changes two things at once: the worker (its next scheduled run uses the new code) and the Netlify site (rebuilds). Neither applies a migration; the API does, as the Fly release command. A worker whose models have a column the database lacks fails its whole cycle. So, for a change with a migration: **deploy the API first** (`git checkout <branch> && fly deploy --ha=false`: the release command runs `alembic upgrade head` on Neon, and old code keeps working because the new columns are nullable), check `GET /digest` and `GET /digest?section=chile` (the second proves the new code is the one live: an old API answers it with the whole world, a new one with a possibly empty list), **then** merge to `main`.

**Rolling back a migration.** `alembic downgrade` of the last revision drops the columns, and a merged worker needs them, so roll back in the reverse order: revert the merge (the worker and the site return to the old code), wait for no run to be in progress, and only then `fly deploy --image <previous image>`; the extra nullable columns can stay in the database, old code ignores them. Dropping them is a separate, deliberate step.

## Removing a source that was already stored

1. Take the feed out of `sources/sources.yaml`, merge, and update your checkout (`git pull`).
2. Dry run: `python backend/scripts/purge_sources.py SOURCE_ID ...`. Read the counts, the warning about unknown ids and `stories_newly_expired` (stories of other outlets that retention would then delete).
3. Run it again with `--apply`. It refuses while a worker cycle runs.
4. The public copy in D1 keeps the text until the next publish. Keep the cron on, set the repository variable `NOW_PUBLISH_EVERY_MIN=0` for one cycle, check that the cycle's report has `published` and no `publish` entry under `skipped`, then delete the variable.

## Operating

| Need | Command or place |
|---|---|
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

## Health alert (Task 41)

`.github/workflows/health.yml` runs every three hours and **fails** (GitHub then mails the failure) when:

- `/health` of the Worker is not `200 ok` (`stale`, `unavailable`, no answer; three tries). `503 empty` is accepted only until `NOW_FIRST_PUBLISH_BY` (default `2027-01-02T12:00Z`); after that, `empty` alerts whether nothing was ever published or the snapshot was lost. A snapshot lost *before* that date is not detected.
- No worker cycle **ran and succeeded** in the last `NOW_ALERT_WORKER_HOURS` (default 5) outside `NOW_QUIET_UTC`. Runs the quiet-hours gate skipped do not count. Failing feeds or summaries are seen only when they turn the worker run red (all feeds down, most summaries failed, a stage error). This is checked before the first publish too.

**How often it mails:** once when it breaks (within about 3 hours), then about once a day while it stays broken: in between, the run is green with a warning annotation. Limits of that: a second, different fault, or a new one after a recovery, inside the same 23 hours waits for the next daily mail. A manual run (*Actions > health > Run workflow*) always reports the real state. `worker.yml` mails its own failed runs separately, one per failed run, with the same notification settings.

**What to check once (not verified here):**

1. GitHub sends the mail of a scheduled workflow to one person: the one who created the workflow (current docs), or who last changed its `cron` or re-enabled it (older docs). So Javier should be the one who merges it; if in doubt, disable and enable the workflow from the Actions tab while signed in as the account that should get the mail.
2. In GitHub *Settings > Notifications > System > Actions*: email on (failed workflows only is enough), and check the address under *Default notifications email*.
3. Test it: set the variable `NOW_ALERT_WORKER_HOURS` to `-1`, run the workflow by hand, expect a red run and a mail to the person who ran it, then delete the variable. This does not prove who receives the scheduled one.
4. GitHub disables scheduled workflows of a public repository after 60 days without repository activity, this one included (it warns by mail first).

If the worker cron is paused on purpose, disable this workflow too.


## The static site (entry screen design, 2026-12-29)

`.github/workflows/publish.yml` reads the feeds every two hours, builds the site with the news and dossier
files and deploys `frontend/dist` as Cloudflare static assets (`frontend/wrangler.toml`, name `now-site`).
No database and no AI. **It is off until the variable `NOW_PUBLISH` is `true`.**

Steps to turn it on:

1. Decide the two open points of the feed terms review (`docs/reviews/feed-terms-review.md`; its verdicts are
   already in `sources.yaml`):
   - Most `title` verdicts are low confidence: nothing conclusive was read, which is not a permission. The list
     at the end of the review says what to read first.
   - Its `extract` verdicts carry conditions the screen does not meet yet: it names the outlet and links, but
     it does not name or link the Creative Commons licence, does not credit the author, and cuts the extract
     at 300 characters (a change, under a NoDerivatives licence). Either meet them or set those feeds to `title`.
2. Set the variable `NOW_PUBLISH=true`. The secrets `CLOUDFLARE_DEPLOY_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`
   of the `production` environment are the ones the Worker deploy already uses.
3. Run *Actions > publish > Run workflow* with `first_run`. The log of the deploy step prints the address.
4. Set the variable `NOW_SITE_URL` to it. Scheduled runs read the previous news files from there, and
   publish nothing if they cannot.

A feed with `news_use: extract` in `sources.yaml` is published with its extract, one with `none` is not
listed, and any other gets title and link only.

**To take the site down:** setting `NOW_PUBLISH` to anything else only stops new runs; what is published stays.
Delete the Worker `now-site` in the Cloudflare dashboard. The browser drops items older than seven days and says
when the list has not been updated, but the files themselves stay readable until then.

**Adding a category** needs nothing: the next run finds it missing from the last publication and starts it empty.

Cloudflare limits, **taken from web search results on 2026-12-29, not read on the pages** (the sandbox
cannot reach developers.cloudflare.com): 20,000 static files per version on Free, 25 MiB a file, requests
to static assets free and unlimited. No limit on deploys per day was found; that is not proof there is none,
so look at the first week of runs. The site is about 36 files and 1 MB before the news files.
Checked locally with `wrangler dev`: `_headers` is applied and unknown paths get the app with status 200
(which is why every reader of a JSON file checks its content type).

A failed run mails as any scheduled workflow does. A feed that fails is listed on the Sources page and does
not fail the run, unless more than half fail.
