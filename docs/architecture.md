# Architecture and deployment topology

Licence: CC BY-NC-SA 4.0 (documentation). Steps to deploy: [deployment.md](deployment.md).

## Pieces

```mermaid
flowchart LR
    subgraph GH[GitHub Actions, every 3 h]
        W[Worker cycle<br/>fetch · normalize · embed · cluster · summarize]
    end
    subgraph Neon[Neon]
        DB[(PostgreSQL + pgvector)]
    end
    subgraph Fly[Fly.io]
        A[Read API<br/>FastAPI, no ML, no LLM key]
    end
    subgraph Netlify[Netlify]
        S[Static front end<br/>React PWA]
        P[/api/* rewrite/]
    end
    F[RSS / Atom feeds] -->|guarded fetch| W
    W <-->|direct connection| DB
    W -->|only the worker<br/>calls the LLM| L{{Gemini / DeepSeek}}
    A -->|reads| DB
    U((Browser)) -->|HTML, JS, CSS| S
    U -->|/api/...| P --> A
    A -.->|reader mode, on demand,<br/>never stored| X[Publisher page]
```

| Piece | Where | Why there |
|---|---|---|
| Database | Neon (PostgreSQL with pgvector) | free tier, `pgvector` available, scales to zero |
| Read API | Fly.io, one small machine that stops when idle | a plain container; the image has no ML libraries, so it stays small |
| Worker | GitHub Actions on a schedule | the multilingual embedding model needs far more memory than the API machine; the runner has it, and it costs nothing in a public repository |
| Front end | Netlify, static files | a CDN, never sleeps; the one rewrite makes the browser see a single origin |

## Why the worker and the API are separate

- **Keys.** The LLM key exists only in the worker's secrets. The API container has no LLM key and no code path that calls one: what a reader reads is never sent to an LLM.
- **Weight.** The API needs `fastapi`, `sqlalchemy` and a few parsers. The worker adds `torch` and `sentence-transformers`. Splitting them keeps the API image around 400 MB instead of several GB and lets it run on 512 MB.
- **Failure.** A worker that fails or is delayed does not take the site down: the API keeps serving the last digest. The page says how old a story is.

## Request path

1. The browser loads static files from Netlify (CSP `default-src 'none'`, `connect-src 'self'`, `Referrer-Policy: no-referrer`).
2. The front end calls `/api/digest`; Netlify forwards it to `https://<app>.fly.dev/digest`, removing the `/api` prefix. The API's paths (`/stories/12`) would otherwise collide with the pages'.
3. The API reads from Neon and answers JSON. Nothing is cached by the service worker (it holds only the app shell).

## Rate limiting behind two proxies

The API limits `/read` per client. Between the browser and the API there are two proxies, Netlify's rewrite and Fly's edge, so `NOW_TRUSTED_PROXY_HOPS=1`: the API trusts only the last `X-Forwarded-For` entry, the one Fly itself appended. A client cannot forge it, but that entry is Netlify's address, so **all visitors share one rate-limit bucket** (per Netlify egress address). That is the safe direction (an abuser can use up the shared allowance for everyone, never bypass it) and it is an accepted limit; the reader also has a hard cap of 4 concurrent reads. If Netlify forwards the visitor's address, raising the value to 2 would give per-visitor limits: to be checked against real traffic, not assumed.

## What is checked and what is not

Checked on the build machine: the API image builds, runs as a non-root user, applies the migrations and answers `GET /digest` against a PostgreSQL 16 database; the front-end build passes its end-to-end and accessibility suite served with the production headers, with zero CSP violations; the service worker's rules are unit tested.

**Not checked** (needs the accounts, see the list in [deployment.md](deployment.md)): Fly, Neon, Netlify and GitHub Actions behaviour with the real services, the real LLM, the real feeds, and the multilingual model on real articles.
