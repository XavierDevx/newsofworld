# Task 12: deployment and architecture

## Javier's literal request (2026-12-09)

> "Empieza con el despliegue (Task 12)."

With it he said that he had enabled private vulnerability reporting, run the two `gh repo edit` commands (the repository is now public) and checked the Recraft plan terms: the free plan does not allow commercial use, the generated images belong to Recraft, are public and only for personal and non-commercial purposes. (Consequence: the README and `LICENSE-DOCS.md` no longer say "all rights reserved" for the logo.)

His answers to the three open choices (asked 2026-12-09, recommendations marked):

| Question | Answer |
|---|---|
| API and database | **Fly.io + Neon** (the alternative offered, recommended, was Render + Neon) |
| Worker | **GitHub Actions on a schedule** (recommended) |
| Front end | **Static host with a rewrite of `/api`** (recommended; Netlify) |

## Why this is a large task

New files that decide how the product reaches the public (image, platform config, a scheduled workflow with secrets, response headers), and it touches CI and the README.

## Contract with the plan, the spec and the earlier tasks

- Plan, Task 12: `fly.toml`, `docs/deployment.md`, `docs/architecture.md`, README status and diagram; **the accounts and keys are created by Javier, never by the agent**; verify `GET /digest` in production; gitleaks over the whole history (done with the pinned CLI, see the review fix DP-2: the action scans only the pushed commits).
- The API has no `/api` prefix and the page routes collide with it (`/stories/12`): the static host forwards `/api/*` to the API and strips the prefix, so the browser sees one origin (Task 11).
- Task 11 review (FE-9 and Task 12 notes): CSP, `Referrer-Policy`, `no-cache` on `sw.js` and `index.html`, immutable caching for `/assets/*`, and the reader URL landing in access logs.
- The API image has **no ML dependencies** (the API never embeds); the worker needs `sentence-transformers` and runs where RAM is plentiful (GitHub Actions), not on the API machine.

## What this slice builds

1. `backend/Dockerfile` and `.dockerignore`: small image, non-root, no ML extra, the source registry inside it.
2. `fly.toml`: the API on Fly.io, migrations as the release command, a health check, `NOW_TRUSTED_PROXY_HOPS`, secrets only through `fly secrets`.
3. `.github/workflows/worker.yml`: one ingestion cycle on a schedule and on demand, one run at a time, hashed dependency locks, secrets from an environment limited to `main`.
4. `netlify.toml` and `frontend/public/_headers`: build, the `/api` rewrite, SPA fallback, CSP and the other headers. The e2e suite serves the build with those exact headers and fails on any CSP violation.
5. `docs/deployment.md` (the steps Javier runs, in order) and `docs/architecture.md` (diagram and the reasons), README updated.

## Left out, on purpose

- Creating accounts, the Neon database, the Fly app, the Netlify site and the secrets: Javier's. The production check of `GET /digest` happens after he has done those steps.
- Lighthouse thresholds in CI, a custom domain, monitoring and alerts.
- Validating clustering with the real multilingual model (Task 6, needs Javier's labelling): the deployment runs the worker with the model that has never been run on real data. Written in `docs/deployment.md` as a risk.

## Acceptance

- The API image builds and answers `GET /digest` against a database (checked locally).
- The built front end passes the e2e suite served with the production headers, with zero CSP violations.
- `docs/deployment.md` lists every step and secret; nothing secret is in the repo; CI green.
