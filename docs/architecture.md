# Architecture and deployment topology

Licence: CC BY-NC-SA 4.0 (documentation). Steps to deploy: [deployment.md](deployment.md).

## Pieces

```mermaid
flowchart LR
    subgraph GH[GitHub Actions, every hour]
        W[Worker cycle<br/>fetch · normalize · embed · cluster · topic and Chile · summarize]
    end
    subgraph Neon[Neon]
        DB[(PostgreSQL + pgvector)]
    end
    subgraph CF[Cloudflare]
        A[Read Worker<br/>no LLM key, read only]
        D[(D1 snapshots)]
    end
    subgraph Netlify[Netlify]
        S[Static front end<br/>React PWA]
        P[/api/* rewrite/]
    end
    F[RSS / Atom feeds] -->|guarded fetch| W
    W <-->|direct connection| DB
    W -->|only the worker<br/>calls the LLM| L{{Gemini / DeepSeek}}
    W -->|publish| D
    A -->|reads| D
    U((Browser)) -->|HTML, JS, CSS| S
    U -->|/api/...| P --> A
```

| Piece | Where | Why there |
|---|---|---|
| Database | Neon (PostgreSQL with pgvector) | free tier, `pgvector` available, scales to zero |
| Read API | a Cloudflare Worker (`cloudflare/`) over D1 rows the worker publishes (Task 35) | free, and a visit never reads the database. The FastAPI app (`backend/now/api.py`) builds what is published, runs locally and on Fly, the rollback |
| Worker | GitHub Actions on a schedule | the multilingual embedding model needs far more memory than the API machine; the runner has it, and it costs nothing in a public repository |
| Front end | Netlify, static files | a CDN, never sleeps; the one rewrite makes the browser see a single origin |

## Why the worker and the API are separate

- **Keys.** The LLM key exists only in the worker's secrets. The API container has no LLM key and no code path that calls one: what a reader reads is never sent to an LLM.
- **Weight.** The API needs `fastapi`, `sqlalchemy` and a few parsers. The worker adds `torch` and `sentence-transformers`. Splitting them keeps the API image around 400 MB instead of several GB and lets it run on 512 MB.
- **Failure.** A worker that fails or is delayed does not take the site down: the Worker keeps serving the last snapshot. The page says how old a story is, and the Digest says when the whole snapshot is over 9 hours old.

## Request path

1. The browser loads static files from Netlify (CSP `default-src 'none'`, `connect-src 'self'` plus the three weather hosts of Task 19, `Referrer-Policy: no-referrer`). If the visitor chose a place for the weather, the browser also calls Open-Meteo (forecast and city search) and BigDataCloud (the name of a position) directly, not through the API; only then, and only with the place's rounded coordinates.
2. The front end calls `/api/digest`; Netlify forwards it to `https://now-api.newsofworld.workers.dev/digest`, removing the `/api` prefix. The API's paths (`/stories/12`) would otherwise collide with the pages'.
3. The Worker reads the stored row from D1 and answers JSON. Nothing is cached by the service worker (it holds only the app shell). There is no reader mode on this path: `/read` answers 404 and the site is built with `VITE_READER=off`.

## Rate limiting behind two proxies

This is about the FastAPI app on Fly, which applies again after a rollback. The Worker has no per-client limit: its bound is the free daily quota.

The API limits `/read` and failed admin logins per client. Between the browser and the API there are two proxies, Netlify's rewrite and Fly's edge, so `NOW_TRUSTED_PROXY_HOPS=1`: the API trusts only the last `X-Forwarded-For` entry. **If Fly appends the address it saw to that header** (which is what the setting assumes), a client cannot forge that entry, and it is Netlify's address, so all visitors share one rate-limit bucket. That direction is safe (an abuser can use up the shared allowance, never bypass it) and is an accepted limit; the reader also has a hard cap of 4 concurrent reads, and the administrator endpoint is not exposed through the site, because a shared bucket would let any visitor lock the owner out of it.

**Verified on 2026-12-09 against the real Fly app:** 40 requests to `/read` with a different forged `X-Forwarded-For` each got 30 x 404 and then 429, in two runs a minute apart, so the forged entries are ignored and `NOW_TRUSTED_PROXY_HOPS=1` stays. **Still not verified:** what Netlify forwards to Fly (the test went straight to the Fly host), so the shared bucket behind the site is assumed, not observed. The check, for a repeat: if Fly had passed the header through, a rotating forged entry would evade the limit completely (reproduced against the code with a simulated pass-through). Send 40 requests to `https://<app>.fly.dev/read?url=https%3A%2F%2Fnews.example%2Fx`, each with a different `X-Forwarded-For: 10.0.0.N`. If a `429` appears, the forged values are ignored (good). If never, set `NOW_TRUSTED_PROXY_HOPS = "0"` in `fly.toml` and deploy: the limit then keys on the address the machine itself sees, which cannot be forged and is shared. Raising the value to 2 for per-visitor limits is only worth doing after seeing what Netlify forwards.

## Supply chain

The worker is the one place that holds the database and LLM keys next to third-party code, so it installs only from hashed locks (`backend/requirements-worker.txt`), and the API image does the same (`backend/requirements-api.txt`). torch alone is pinned by version from PyTorch's CPU index. The secrets sit in a GitHub environment limited to `main`, the workflow's token is read-only, and a failure prints the error class only. Residual risks are listed in deployment.md.

## What is checked and what is not

Checked on the build machine: the API image builds, runs as a non-root user, applies the migrations and answers `GET /digest` against a PostgreSQL 16 database; the front-end build passes its end-to-end and accessibility suite served with the production headers, with zero CSP violations; the service worker's rules are unit tested.

**Not checked** (needs the accounts, see the list in [deployment.md](deployment.md)): Fly, Neon, Netlify and GitHub Actions behaviour with the real services, the real LLM, the real feeds, and the multilingual model on real articles.
