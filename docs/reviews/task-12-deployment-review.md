# Task 12 deployment slice: independent review

Branch `fase-1-despliegue` against `main` (commits 3ca4c27 and e16a3ea). Reviewer: not the author. Date of review: 2026-12-09.

Licence: CC BY-NC-SA 4.0 (documentation).

## Verdict

**No critical findings. Nothing here blocks the first deploy.** The slice is careful, and its main security decisions hold up when tested: the worker workflow cannot be reached from a pull request, fork or issue; the image is small and non-root; the CSP matches the real build, and the e2e test that checks it is not vacuous.

There are **3 important** findings. Two are about the worker workflow's supply chain and the gitleaks job, and one is about an unverified trust assumption in the proxy chain. There are **9 minor** ones. Most of what the slice leaves unverified depends on Fly and Netlify behaviour that cannot be tested offline. Those items are listed at the end, so the first deploy can check them.

How each finding was established is marked as **R** (reproduced here), **C** (read in code or config) or **K** (inferred from knowledge of a service that could not be tested).

## What was checked and found fine

Secrets and supply chain:

- **Triggers (C).** `worker.yml` has only `schedule` and `workflow_dispatch`, with no inputs. There is no `pull_request`, `pull_request_target`, `issues` or `issue_comment` trigger, and no `${{ github.event.* }}` interpolated into a `run:`. Fork PRs, issues and comments cannot start it or change what it runs. `ci.yml` (push and pull_request) uses no secret other than the read-only `GITHUB_TOKEN`.
- **Token (C).** Top-level `permissions: contents: read` in both workflows.
- **Secrets scoping (C).** Secrets appear only in the `env:` of the last step. The two `pip install` steps do not receive them.
- **The `if: github.repository == ...` guard (C).** It is sound against forks. Forks also have schedules disabled and no secrets, so it is a second layer. It matches the real remote (`XavierDevx/newsofworld`). See DP-9 for the rename case.
- **Secrets in logs (R and C).** The Gemini key travels in the `x-goog-api-key` header, not in the URL (`llm.py:37`). The report holds counts, source ids and exception class names only. Feed errors carry type and host only. `httpx` and `httpcore` log levels are forced to WARNING. I ran the worker with a wrong-password `DATABASE_URL` and a fake LLM key. The password and the key appeared nowhere in output. The one leak is host, port and user (DP-6).
- **Dependency confusion on torch (C).** `pip install torch --index-url https://download.pytorch.org/whl/cpu` uses `--index-url`, not `--extra-index-url`. PyPI is replaced for that command, so there is no confusion. The next command finds torch already satisfied and does not reinstall it. This is the documented way to install CPU torch.
- **Action tags exist and the bumps are runtime-only (R).** `git ls-remote` shows `actions/checkout` v7, `setup-python` v7, `setup-node` v7, `cache` v6 and `gitleaks-action` v3. I cloned each tag. All declare `using: node24`. The checkout v7 changelog only adds a fork-PR block for `pull_request_target`/`workflow_run`. The gitleaks v3 commit is "migrate to Node 24 runtime". The worker job (which has secrets) uses only first-party `actions/*`, so tag pinning there is a reasonable risk. See DP-1 for the real exposure.
- **`cache: pip` (C).** It works with `pyproject.toml` through `cache-dependency-path`. Editable install plus a separate torch index is not a problem for it, because it caches wheels.
- **Secrets and article text in the repo (R).** I grepped the diff and the whole history (71 commits) with patterns for Google keys, `sk-`, GitHub tokens, AWS, Slack, private keys, DB URLs with passwords and Neon hosts. There were no hits. The diff contains no third-party article text. The e2e fixtures are invented.

Container and API:

- **Image contents (R).** I inspected `now-api`. It runs as uid 10001. `/app` holds only `backend/alembic*` and `sources/` (`sources.yaml`, `SCHEMA.md`). No tests, docs, `.git`, frontend or eval data. The size is 405 MB, matching "around 400 MB".
- **Migrations and API (R).** Using `postgres://now:now@...` (not the `+psycopg` form), `alembic upgrade head` in the image created all tables and stamped revision 0003 on a throwaway PostgreSQL 16 database. The API then answered `GET /digest` with `{"stories":[],"end":true}`. With `--memory=512m` it used 78 MiB at idle. Reader mode under load was not tested.
- **Health check and docs exposure (R).** `/openapi.json` returns 200 even with an unreachable database (the DB-free check the comment describes). `/digest` returns 500 in that case, so the check does not detect a bad `DATABASE_URL`. The migrations would fail first, so that is fine. `/docs` and `/openapi.json` are public on the Fly host. This is not a problem: the API is public and read-only, and the admin endpoint is token-protected.
- **Fly config (K).** The `fly.toml` keys and values are valid as I know them: `[http_service]`, `[[http_service.checks]]`, `auto_stop_machines = "stop"`, `[[vm]]`, `[deploy] release_command`.

Browser side:

- **CSP against the real build (R).** I ran `npm ci && npm run build` in a copy. `dist/index.html` has one `type=module` script with `src` and one stylesheet link, with no inline script or style. The CSS has no `url()` other than the same-origin woff2 files and no `data:`. The JS has no `eval` or `new Function`. There is no iframe. The only inline style left was removed by the diff. Note that React `style={{}}` props are set through the CSSOM and are allowed by `style-src 'self'`, so the CSS refactor was not strictly required. It is harmless.
- **All eight CSP-relevant response types carry the `/*` headers (R).** The preview server returns them for `/`, an SPA path, `/sw.js`, `/assets/*`, the manifest and `/_headers`.
- **The CSP test is not vacuous (R).** In a copy, I removed one directive at a time and ran only that test. Removing `font-src` gave 110 violations. Removing `connect-src`, `style-src` or `img-src` each made it fail. Limits: removing `manifest-src` did not fail it (headless Chrome does not fetch the manifest on its own). `worker-src` falls back to `script-src`, so removing it changes nothing. The `securitypolicyviolation` listener lives on `document`, so it cannot see violations inside a worker.
- **The service worker runs under the CSP (R).** With the preview server and the CSP, a script registered `sw.js`. It installed and activated, and it cached the shell (`/favicon.svg`, `/logo.svg`, the manifest, `/`, the hashed JS, CSS and a woff2). The full e2e suite passes (32 tests).
- **vite stamping plugin (R).** Two builds in separate checkouts produce the same `now-shell-b53fb2c16efd`. A missing placeholder fails the build loudly. Subdirectories in `public/` are ignored by the hash without error. This is benign, since the shell list has only top-level files. `apply: "build"` limits the plugin to `vite build`.
- **`productionHeaders` parser (R).** CRLF and a `/*` block that is not first both work. See DP-10 for the one failing input.

Backend code:

- **`provider_from_env` / `_key` (R).** Empty key gives `KeyError(name)` and the worker prints `missing environment variable GEMINI_API_KEY` and exits 2. Empty `NOW_LLM_PROVIDER` falls back to gemini. Missing `NOW_LLM_MODEL` for gemini exits 2. A short `NOW_ADMIN_TOKEN` exits 2.
- **`normalize_url` and `alembic/env.py` (R).** `postgres://` and `postgresql://` work. A scheme inside the password is untouched. Already-explicit URLs are untouched. Alembic with the empty `sqlalchemy.url =` in `alembic.ini` falls back to `DATABASE_URL` and normalizes it (migrated successfully above).
- **Quality gates (R).** `pytest tests/test_db_url.py tests/test_llm.py` gives 14 passed, `ruff check`, `ruff format --check` and `mypy now` are clean.

## Findings

### DP-1 (important): the worker runs unpinned PyPI code and an unpinned model with the production secrets

**Where:** `.github/workflows/worker.yml:32-34`, `backend/now/cluster.py:46`. **Established by:** C.

**What is wrong.** Both `pip install` commands resolve the newest release of torch, sentence-transformers, transformers and the whole transitive tree on every cache miss, with no lockfile and no hashes. The same job then runs `python -m now.worker` in a process whose environment holds `DATABASE_URL` and the LLM keys. `SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")` also loads the head revision of the model from Hugging Face. Keeping secrets out of the install steps does not help: any package the worker imports can read `os.environ`.

**Failure scenario.** One compromised release of any of the roughly 100 resolved packages (a hijacked maintainer account, a typosquat of a transitive dependency, a malicious `.pth` file) reads `DATABASE_URL` and both API keys on the next 3-hour run. The log is public but masking does not matter, since the code can send them anywhere. The ledger (M14) accepted "no lockfile" and "actions pinned by tag" before the repo had production secrets. This slice changes that.

**Suggested fix.** Generate a hashed lock once (`uv pip compile backend/pyproject.toml --extra ml --generate-hashes`, with the CPU torch index for the torch line) and install with `pip install --require-hashes -r ...`. Pin the model with `SentenceTransformer(MODEL_NAME, revision="<commit>")`. If that is too much for a portfolio project, record it in the ledger as an explicit accepted risk next to M14.

### DP-2 (important): the gitleaks job does not scan "the whole history", and the docs say it does

**Where:** `docs/deployment.md:73`, `.github/workflows/ci.yml:45-50`, plan acceptance in `docs/tasks/task-12-deployment.md`. **Established by:** C (read the action source at tag v3.0.0, `src/gitleaks.js`).

**What is wrong.** On a `push` event the action runs `gitleaks detect --log-opts="--no-merges --first-parent <base>^..<head>"`, where base and head come from the push payload. That is the pushed commit range only, and it skips merge commits and commits that arrive through a merged side branch. `fetch-depth: 0` makes the clone complete, but the scan range is still the push. No step scans the repo as a whole. The deployment doc tells the owner "runs gitleaks over the whole history on every push; keep it green", and the Task 12 plan says "gitleaks over the whole history".

**Failure scenario.** A key committed on a side branch, then merged with a merge commit, is not scanned. A key in a commit older than the first tracked push is never scanned. The owner reads a green job as "the history is clean".

**How the current state looks.** My own regex pass over all 71 commits found nothing (see above), but that is not gitleaks.

**Suggested fix.** Run gitleaks once over the full history locally (`gitleaks detect --source . --log-opts="--all"`) and note the result in the ledger. Change the doc wording to "scans each push". To get a recurring full scan, run the gitleaks CLI directly in a job, or set `GITLEAKS_VERSION` and call `gitleaks detect` yourself. Related minor point: the action downloads the latest gitleaks release at runtime (`GITLEAKS_VERSION` unset, no checksum). In this job that is limited to the read-only `GITHUB_TOKEN`, so the impact is low, but it is fetched and executed code that is not pinned.

### DP-3 (important): the rate-limit design rests on a Fly behaviour that is stated as fact and was not checked

**Where:** `docs/architecture.md:52`, `fly.toml:17`, `backend/now/api.py:110-120`. **Established by:** R for the code semantics, K for Fly.

**What is wrong.** The text says the API "trusts only the last `X-Forwarded-For` entry, the one Fly itself appended. A client cannot forge it." That holds only if Fly's edge appends to a client-supplied `X-Forwarded-For` (or replaces it). I could not confirm either. `deployment.md` flags that Netlify's behaviour is unknown, but nothing flags the Fly half.

I reproduced the code behaviour against the running container (`NOW_TRUSTED_PROXY_HOPS=1`). With `X-Forwarded-For: spoofN, 9.9.9.9` all 35 requests landed in one bucket and requests 31 to 35 got 429. That is correct if Fly appends. If the last hop passes the header through unchanged, rotating a single forged entry (`10.0.0.N`) gave 35 times 404 and no 429, so the limit is evaded completely.

**Related: two machines by default (K).** To my knowledge `fly deploy` on a first deploy creates two machines for a service app unless `--ha=false` is passed. Rate-limit state is in memory per process, so there would be two buckets (limits roughly doubled), and the text "one small machine" in `architecture.md` would be wrong.

**Suggested fix.** After the first deploy, verify it with a throwaway log line or a test route: send `X-Forwarded-For: 1.2.3.4` through both `fly.dev` directly and Netlify, and look at what the app sees. Prefer reading `Fly-Client-IP` for the Fly hop (Fly sets it itself), since it does not depend on position in a list. Add `--ha=false` to the deploy command, or `fly scale count 1`, and say so in `deployment.md`. Until then soften the sentence in `architecture.md` to "if Fly appends...".

### DP-4 (minor): any visitor can lock the admin out of `POST /sources/opml` through the Netlify path

**Where:** `netlify.toml:15-18`, `backend/now/api.py:347-357`. **Established by:** R.

**What is wrong.** Because all Netlify traffic shares one rate-limit key, ten requests with a wrong token to `https://<site>/api/sources/opml` fill the shared auth-failure window. After that, even the correct token gets 429 for 5 minutes (limit check precedes token check). I reproduced it: 10 wrong tokens from the shared key returned 401 and then 429, the correct token from the same key returned 429, and the same token from a different key returned 200. `architecture.md` describes only the reader being exhausted, not this.

**Failure scenario.** A bored visitor keeps the admin from importing feeds through the site indefinitely (one request per 5 minutes is enough to keep it up). The admin can still use `fly.dev` directly, but nothing says so.

**Suggested fix.** In `netlify.toml`, add a rule before the `/api/*` rewrite that answers `/api/sources/opml` with 404 (or 403), and say in `deployment.md` that admin calls go straight to the Fly host. It also removes an admin endpoint from the public site.

### DP-5 (minor): the worker does not exit 2 when `DATABASE_URL` is missing or empty, contrary to the docs

**Where:** `docs/deployment.md:54`, `backend/now/config.py:28`, `backend/now/worker.py:206-217`. **Established by:** R.

**What is wrong.** The docs promise exit 2 "when a variable is missing (it says which)". That is true only for the LLM variables and a short admin token. If `DATABASE_URL` is absent, `Settings` silently falls back to `localhost:5432` and the run dies with a connection traceback and exit 1. If the GitHub secret is unset, it arrives as `""`, and the run dies with `sqlalchemy.exc.ArgumentError: Could not parse SQLAlchemy URL from given URL string` and exit 1. I ran both. This is exactly the first-deploy mistake the `_key` change was meant to catch, applied to the one variable that matters most.

**Suggested fix.** In `main()`, treat a missing or empty `DATABASE_URL` as `missing environment variable DATABASE_URL`, exit 2. Do not fall back to the localhost default in the worker.

### DP-6 (minor): a database failure prints host, port and user to the public log

**Where:** `backend/now/worker.py:172` (`engine.connect()` is outside every try block in `run_cycle`), `worker.py:206-217`. **Established by:** R.

**What is wrong.** `run_cycle` guards its stages and keeps "type only" in the report, but the first connection is unguarded. A bad password, a suspended Neon project or a quota error ends in a full traceback. With a wrong password I got: `connection to server at "127.0.0.1", port 5432 failed: FATAL: password authentication failed for user "now"`. The password was not printed. On Neon that line would print the endpoint host and the user name in a public Actions log. GitHub's masking only hides the exact secret string, not the host or user taken from it.

**Suggested fix.** Wrap the connect (or `run_cycle`) in `main()`, catch `Exception`, print `cycle aborted: <type name>`, exit 1. That matches the policy the rest of the file already follows.

### DP-7 (minor): logo and licence wording

**Where:** `README.md` (Logo and Third-party notices sections), `THIRD-PARTY.md`, `LICENSE-DOCS.md`, `frontend/src/assets/logoPath.ts:1`. **Established by:** C.

The facts given (Recraft free plan: owned by the provider, public, non-commercial only, provenance metadata removed) are reflected correctly in README and LICENSE-DOCS, and I found no leftover "all rights reserved" for the logo. Five points remain.

1. **THIRD-PARTY.md does not list the logo.** The file says it lists the third-party works the built front end redistributes. The README now says the project does not own the logo, so by the project's own logic it belongs there.
2. **The README names only `frontend/public/logo.svg`.** The same artwork is also in `favicon.svg`, `icon-192.png`, `icon-512.png`, and as the path in `frontend/src/assets/logoPath.ts`, which is a source file under the PolyForm code licence and is compiled into the bundle.
3. **"so this note is the disclosure".** The provenance metadata was stripped, and a README note is not a substitute for it. Say what happened ("the metadata was removed and is disclosed here") and avoid implying the note replaces it. I make no claim about whether the removal conflicts with Recraft's terms.
4. **"That fits this noncommercial portfolio project"** is a legal conclusion, and the README itself adds "not legal advice". A portfolio used to look for work is a grey area under "personal and non-commercial". Either drop the sentence or say "appears to fit".
5. **`LICENSE-DOCS.md` says the logo is "not owned by the project: it is an AI-generated image under a free plan".** That is accurate and consistent with the README.

**Suggested fix.** Add a THIRD-PARTY row for the logo and its derivatives, list all the files in the README, and soften points 3 and 4.

### DP-8 (minor): `normalize_url` handles only two lowercase forms

**Where:** `backend/now/db.py:8-13`. **Established by:** R.

Checked inputs: `POSTGRESQL://` stays unchanged and fails with `NoSuchModuleError`. `postgresql+psycopg2://` fails with `ModuleNotFoundError` (only psycopg 3 is installed). A leading space gives `ArgumentError`. `postgresql://u:p@h/db\n` becomes a database name `'db\n'`, though a Neon URL ending in `?sslmode=require` is saved by urllib stripping newlines (checked). Everything the docs promise works (`postgres://`, `postgresql://`, `+psycopg`). A pasted secret with stray whitespace is the realistic case.

**Suggested fix.** `url = url.strip()`, match the scheme case-insensitively, and map `postgresql+psycopg2` too (or fail with a clear message). Add the cases to `test_db_url.py`.

### DP-9 (minor): the repository guard breaks silently on a rename or transfer

**Where:** `.github/workflows/worker.yml:17`. **Established by:** C.

`github.repository == 'XavierDevx/newsofworld'` skips the job when the repo is renamed or moved. The workflow then shows as skipped, and nothing alerts anyone. Fork protection does not need a hard-coded name: `if: ${{ !github.event.repository.fork }}` does the same without the rename trap.

Related hardening, not a flaw: repository-level secrets are readable by a workflow run from any branch by anyone with write access (a branch with a modified `worker.yml`, started with `workflow_dispatch` through the API). Moving the three secrets into an Actions environment limited to the `main` branch removes that. Also consider `persist-credentials: false` on checkout (the read-only token is otherwise left in `.git/config` for the later steps).

### DP-10 (minor): an indented comment in the `/*` block of `_headers` breaks the e2e server

**Where:** `frontend/vite.config.ts:36-50`. **Established by:** R.

Test input `/*\r\n  A: b:c\r\n  # note\r\n  B: 2` parsed to `{ A: "b:c", "# note": "# note", B: "2" }`. Node would then throw on an invalid header name for every preview response. This fails loudly, in tests only, and the current `_headers` has no such line. Skip lines whose trimmed form starts with `#`, and throw if a header line has no colon.

### DP-11 (minor): the `api-image` CI job does not exercise what Fly runs

**Where:** `.github/workflows/ci.yml:35-42`. **Established by:** C and R.

The job checks `id -u` and `import now.api`. It does not start the `CMD` (so a typo in the uvicorn flags would first show at deploy) and does not hit `/openapi.json`, the Fly health check path. I confirmed that the container serves `/openapi.json` with 200 without any database, so a CI step could do `docker run -d -p 8000:8000 now-api` and `curl -f localhost:8000/openapi.json`. Running `alembic upgrade head` against the existing Postgres service container is possible too.

## Not verifiable offline (check on the first deploy)

Listed so the first deploy has a checklist. I do not assert any of these as true or false.

- **Netlify header application.**
  - Do `_headers` rules apply to the proxied `/api/*` responses and to the SPA fallback? I believe `_headers` does not apply to proxied (external rewrite) responses. Nothing in the app depends on it, because the API returns JSON.
  - Does a `/index.html` rule match `/` and `/story/1`? Netlify's own default (`max-age=0, must-revalidate`) would cover both, so the failure mode is benign.
  - Is `/_headers` itself served? Harmless.
- **Netlify rewrite semantics.** Query strings, methods (POST), `Host`, and request headers (especially `Authorization`) through the `status = 200` rewrite to `fly.dev`. Whether Netlify forwards the visitor address, and in which header.
- **Netlify proxy timeout.** I recall a limit around 26 seconds on proxied rewrites. The reader allows up to 30 s of body download (`reader.py:30`, `DEADLINE_S`). A slow publisher would then show Netlify's error instead of the API's structured 502. Check it with a slow read.
- **Fly.** Whether `X-Forwarded-For` is appended (DP-3). Whether the release-command machine receives the app secrets (I believe it does). The two-machine default. Whether `fly scale count 0` is valid as written (I believe so; `fly machine stop` is the alternative I know for certain). Whether the health checks keep a machine awake (I believe they do not, since they run from the host, not through the proxy).
- **Neon.** The statement that psycopg prepared statements break behind the pooler is conservative. Recent PgBouncer versions support protocol-level prepared statements and Neon's pooler may too. The advice to use the direct host is right for the advisory lock either way. The `-pooler` host naming is as I know it. `pgvector` is available to the project owner as I know it.
- **GitHub Actions.** The 60-day pause for scheduled workflows in public repositories matches what I know. `workflow_dispatch` only appears in the Actions UI once the workflow file is on the default branch, and `deployment.md` step 3 does not say to merge the branch first (add a line).
- **Reader memory under load** in the 512 MB machine (trafilatura and lxml on large pages). Only the idle figure (78 MiB) was measured.

## Summary table

| ID | Severity | One line | How established |
|---|---|---|---|
| DP-1 | important | The worker runs unpinned PyPI packages and an unpinned model with DB and LLM secrets in its environment | C |
| DP-2 | important | The gitleaks job scans each push, not "the whole history"; docs and plan claim otherwise; the binary is downloaded unpinned | C |
| DP-3 | important | The rate-limit claim "the entry Fly appended" is unverified; the evasion case and the two-machine default are not covered | R (code), K (Fly) |
| DP-4 | minor | Ten bad tokens through Netlify lock the admin out of `/sources/opml` for 5 minutes | R |
| DP-5 | minor | Missing or empty `DATABASE_URL` does not give exit 2 as documented | R |
| DP-6 | minor | A DB connection failure prints host, port and user in a public traceback | R |
| DP-7 | minor | Logo wording: THIRD-PARTY omits it, derivatives not listed, "this note is the disclosure", "fits" is a legal claim | C |
| DP-8 | minor | `normalize_url` misses uppercase scheme, `+psycopg2`, surrounding whitespace | R |
| DP-9 | minor | The repository-name guard silently disables the worker after a rename; hardening via an environment | C |
| DP-10 | minor | An indented comment in `_headers` `/*` becomes a bogus header and breaks the preview | R |
| DP-11 | minor | `api-image` CI job does not start the CMD or hit the health-check path | C, R |

## Resolution (2026-12-09)

No critical findings. All eleven fixed in the commit after the review, except where a limit is stated.

| Finding | Fix |
|---|---|
| DP-1 | Hashed locks generated by `backend/scripts/lock.sh`: `requirements-api.txt` (Docker image, built and run with `--require-hashes --no-deps`) and `requirements-worker.txt` (installed in the worker the same way; verified in a clean venv: only torch is missing, as designed). `pip-audit` runs on both in `make audit`. `NOW_EMBEDDER_REVISION` pins the Hugging Face model (code and test; the owner sets the commit hash). **Accepted limit:** torch comes from PyTorch's CPU index pinned by version only, because that index was unreachable from the build machine, so neither its hash nor the existence of `torch==2.15.0+cpu` there could be checked; the first worker run shows it. The model stays unpinned until the variable is set. |
| DP-2 | The gitleaks action is replaced by the pinned CLI image (v8.30.1) run over all refs on every CI run, and it was run now: 69 commits, no leaks. Docs reworded. |
| DP-3 | The claim about Fly is stated as an unverified assumption, with a concrete check and a fail-closed fallback (`NOW_TRUSTED_PROXY_HOPS=0`) in architecture.md. `fly deploy --ha=false` in the steps. **Accepted limit** until the first deploy. |
| DP-4 | `netlify.toml` answers `/api/sources/opml` with 404; the docs say admin calls go to the Fly host. |
| DP-5, DP-6 | The worker exits 2 with "missing environment variable DATABASE_URL" for a missing, empty or blank value, and any other failure prints `cycle aborted: <class>` and exits 1. Tests in `tests/test_worker_main.py`. |
| DP-7 | THIRD-PARTY.md lists the logo and its derivatives; README lists all the files and says the removal of the metadata is disclosed (instead of "this note is the disclosure"); the "fits" sentence is softened. |
| DP-8 | `normalize_url` strips whitespace, matches the scheme case-insensitively and maps `postgresql+psycopg2`; other drivers are left alone. Tests added. |
| DP-9 | `if: !github.event.repository.fork`, `environment: production` (secrets in an environment limited to `main`, steps in deployment.md), `persist-credentials: false` on every checkout. |
| DP-10 | The `_headers` parser trims lines (CRLF, indented comments) and fails with a clear message on a line without a colon. |
| DP-11 | The `api-image` job now starts a PostgreSQL service, runs the release command (`alembic upgrade head`) with a `postgres://` URL, starts the container the way Fly does and checks `/openapi.json` and `/digest`. |

Added to the first-deploy checklist (deployment.md): the Run workflow button needs the workflow on `main`; Netlify's proxy time limit against the reader's 30 s deadline.
