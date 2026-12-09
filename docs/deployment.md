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
2. Copy the **direct** connection string (not the pooled one, the host without `-pooler`). Two things in the project need a session: the worker holds a PostgreSQL advisory lock across transactions, and psycopg's prepared statements break behind a transaction-mode pooler.
3. `postgres://` and `postgresql://` URLs are accepted as they come (the code selects the `psycopg` driver). Keep `?sslmode=require`.
4. The first migration runs `CREATE EXTENSION IF NOT EXISTS vector`. Neon allows `pgvector` for the project owner; if it refuses, enable the extension in the Neon console and run the deploy again.

Keep the string for steps 2 and 3; call it `DATABASE_URL`.

## 2. API (Fly.io)

```bash
fly auth login
fly launch --no-deploy --copy-config --name <your-app-name>   # if the name in fly.toml is taken
fly secrets set DATABASE_URL='<the direct Neon URL>'
fly secrets set NOW_ADMIN_TOKEN="$(openssl rand -hex 32)"     # optional; without it POST /sources/opml is disabled
fly deploy
```

`fly deploy` builds `backend/Dockerfile`, runs `alembic upgrade head` as the release command (a failed migration stops the deploy) and starts the API. If you changed the app name, change the host in `netlify.toml` to the same one.

Check:

```bash
curl -s https://<your-app-name>.fly.dev/digest
# {"stories":[],"end":true}   (empty until the worker has run)
```

## 3. Worker (GitHub Actions)

In the repository, Settings, Secrets and variables, Actions:

| Kind | Name | Value |
|---|---|---|
| Secret | `DATABASE_URL` | the direct Neon URL |
| Secret | `GEMINI_API_KEY` | the Gemini key (or `DEEPSEEK_API_KEY` for DeepSeek) |
| Variable | `NOW_LLM_PROVIDER` | `gemini` (default) or `deepseek` |
| Variable | `NOW_LLM_MODEL` | required for Gemini: a current model name |

Then Actions, `worker`, Run workflow. The last line of the log is a JSON report (`fetched`, `new_articles`, `new_stories`, `enriched`, `errors`). A feed that fails is listed and is routine; the run fails (exit 1) only when a stage or the whole cycle fails, and with exit 2 when a variable is missing (it says which). After that it runs every three hours.

The log is public in a public repository. The report holds counts and error classes, no URLs with tokens and no keys.

## 4. Front end (Netlify)

New site from Git, this repository. `netlify.toml` sets the build (`frontend`, `npm ci && npm run build`, publish `dist`), the `/api/*` rewrite to the API and the single-page fallback. `frontend/public/_headers` carries the CSP and the caching rules.

Check, replacing the host:

```bash
curl -s https://<site>/api/digest                      # the same JSON as step 2
curl -sI https://<site>/ | grep -i -E "content-security-policy|referrer-policy"
curl -sI https://<site>/sw.js | grep -i cache-control  # no-cache
curl -sI https://<site>/story/1 | head -1              # 200: the app's fallback
```

## 5. Before making the repository known

The repository is public. The `secrets` job of CI runs gitleaks over the whole history on every push; keep it green. If it ever reports a key, **rotate the key first**, then clean the history.

## Operating

| Need | Command or place |
|---|---|
| API logs | `fly logs` |
| Roll back the API | `fly releases`, then `fly deploy --image <previous image>` |
| Stop the API | `fly scale count 0` |
| Pause ingestion | disable the `worker` workflow in Actions |
| Rotate a key | change the secret (`fly secrets set`, or GitHub) and run the worker once |

## Not verified (treat as risk)

- **The deployment itself.** Fly, Neon, Netlify and Actions have not been run with these files: the image, the migrations, the API, the headers and the service worker were tested on a build machine only. Expect to fix small things in the first deploy (for instance, Netlify resolves `publish` relative to `base`; if its build says otherwise, adjust `netlify.toml`).
- **Rate limiting behind Netlify** (see architecture.md): whether Netlify forwards the visitor's address is unknown, so all visitors share one allowance.
- **The multilingual embedding model has never run on real articles**, and the clustering threshold (0.78) has not been tuned (Task 6 needs hand-labelled data). A first run will cluster with an untested setting.
- **The Gemini and DeepSeek adapters** have only been tested with recorded responses.
- **The curated feed URLs** (16, all `link_only`) have not been checked live, and there are no Chilean sources yet.
- Actions' scheduled runs can be delayed by minutes, and GitHub pauses scheduled workflows in a public repository after 60 days without repository activity.
- The reader sends the article URL in a query string, so it appears in Fly's request logs.
