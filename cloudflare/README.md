# cloudflare/: the Worker that serves the snapshots (Task 35)

`worker.js` answers under the API's own paths from the rows `backend/now/publish.py` stores in
Cloudflare D1. The plan is `docs/tasks/task-35-cloudflare-worker.md`. Nothing here needs a secret to
test or to try locally; deploying is `.github/workflows/cloudflare-deploy.yml` (not run yet).

| File | What it is |
|---|---|
| `worker.js`, `wrangler.toml`, `package.json` | the Worker, its config (the database id is a placeholder) and its one dependency (`wrangler`) |
| `test/worker.test.mjs`, `test/d1.mjs` | unit tests on Node's runner over `node:sqlite` (`npm test`) |
| `test/conformance.mjs` | runs a fixture's requests through the Worker; used by `backend/tests/test_worker_conformance.py`, which compares every answer with FastAPI's |
| `seed-local.mjs` | fills the **local** D1 of `wrangler dev --local` from a conformance fixture |
| `smoke-local.mjs` | the local smoke below, in one command |

## Tests

```sh
cd cloudflare && npm ci && npm test                    # unit tests, Node >= 22
cd backend && .venv/bin/pytest tests/test_worker_conformance.py   # Worker vs FastAPI, same data
```

The conformance test seeds the test database, builds the snapshot with `build_snapshots`, asks the
FastAPI app and the Worker the same ~95 requests and fails on any difference in status,
`Content-Type`, `Allow` (405) or JSON body, except the divergences listed in the test with their
reason. Without Node 22 it skips locally and fails in CI.

## Local smoke with `wrangler dev --local` (no Cloudflare account, no token)

1. Write a synthetic fixture (never real data) and keep it outside git:

   ```sh
   cd backend && NOW_CONFORMANCE_FIXTURE_OUT=/tmp/now-fixture.json .venv/bin/pytest tests/test_worker_conformance.py
   ```

2. Run the whole smoke (starts `wrangler dev --local` on workerd with an empty local D1, checks it,
   seeds it, checks every route, stops):

   ```sh
   cd cloudflare && npm ci && node smoke-local.mjs /tmp/now-fixture.json    # or: npm run smoke -- /tmp/now-fixture.json
   ```

   Expected: `/health` is **503 `empty`** and `/digest` 503 before the seed (the local database has no
   table yet, as a Cloudflare database that was never published to), then **200 `ok`** and 200 on every
   list, story (`en`, `es`), `/sources` (with `limit=500&offset=500`), 404/422/405 where the API gives
   them, and `/read` 404 (reader paused). The script exits non-zero on any mismatch.

By hand, the same thing:

```sh
cd cloudflare
npx wrangler dev --local --port 8799 &                  # state lives in cloudflare/.wrangler/ (git-ignored)
curl -i localhost:8799/health                           # 503 {"status":"empty",...}
node seed-local.mjs /tmp/now-fixture.json               # runs `wrangler d1 execute DB --local`
curl -i localhost:8799/health                           # 200 {"status":"ok",...}
curl -s "localhost:8799/digest?section=chile" ; curl -s localhost:8799/stories/1?lang=es
curl -s "localhost:8799/sources?limit=500&offset=500" ; curl -i localhost:8799/robots.txt
```

`seed-local.mjs` renews the `meta:published` stamp to the current time (the fixture's clock is frozen
in December 2026, which `/health` would call `stale`). The placeholder `database_id` in
`wrangler.toml` is accepted by the local run: the local D1 is keyed by the binding.
