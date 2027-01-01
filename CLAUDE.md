# NOW: News of World

Read `docs/superpowers/specs/2026-12-07-now-design.md` first. It is the approved design. Then read `docs/superpowers/specs/2026-12-29-now-context-design.md` (approved 2026-12-29): where the two differ on what the product is, the newer one wins.

## Status

**PAUSED since 2026-12-25. Read `docs/RESUMING.md` before turning anything on.** The text below is the state at the pause.

Updated 2026-12-22. **Everything built so far is merged into `main`, except `task-35-t8` and the Task 42/43 design branch.** Phase 1 (Tasks 1 to 12: core pipeline, API, reader, deployment, front end) is done and independently reviewed (findings in `docs/reviews/`). Since then, merged: sources and sections (13, 14), list rows and summary language (15, 16), Home, Back link, weather (17 to 19), worker timing and ingestion speed (20, 21), Health & Science (22), LLM retry (23), retention and a better evaluation sample (24, 25), and the Home with the day's most covered stories with "distinct sources" wording (2026-12-10). Tasks 20 to 25 and the Home update were independently reviewed on 2026-12-10 (no Critical finding; the fixes are Task 27, `docs/tasks/task-27-review-fixes.md`, merged on 2026-12-10 after the API was deployed with migration 0005: `sources.outlet`, deletion tombstones). Task 28 (`docs/tasks/task-28-remove-guardian-nyt.md`, merged 2026-12-10) removed the eight Guardian and NYT feeds (138 sources) and added `scripts/purge_sources.py`; the purge was run by Javier on 2026-12-10 at about 22:15 Santiago (443 articles, 89 stories repaired, 328 deleted, 10 source rows) and the API redeployed. Task 29 (`docs/tasks/task-29-egress.md`, merged 2026-12-11 at 10:58 Santiago, `0fa640b`) cut the data the worker reads from Neon after the transfer warning (Neon showed 4.75 GB of the 5 GB Free allowance used that morning); its independent Opus review was ordered after the merge because of the urgency. Tasks 30 and 31 are merged on 2026-12-11 (`2de09b1`, `ad7570b`) and independently reviewed by Opus (no Critical or Important finding; the Minor ones are fixed). Task 30 (`docs/tasks/task-30-review-fixes.md`) fixes what the review of Task 29 found (one Important in the clustering equivalence, extra transfer in topics, cluster and `/read`, and an in-process cache on the API lists, `NOW_API_CACHE_S`); the API needs `fly deploy --ha=false` to take effect on the API side (pending when this was written). Task 31 (`docs/tasks/task-31-api-ranking.md`, on top of 30) makes the list endpoints read about 1 MB instead of 18 MB per request by ranking with a score upper bound in SQL; the results are the same as the full read (tests compare both). Task 32 (`docs/tasks/task-32-automation.md`, merged 2026-12-12) makes summaries go to the stories that need one, raises the API list cache to an hour and skips worker cycles from 03:00 to 10:00 UTC. **Retention deletion is ON** since 2026-12-22 20:00 UTC (`NOW_PRUNE=delete`, set by Javier; first cycle deleted 2,000 stories; Neon snapshot `antes-de-now-prune-2026-12-22` taken before). Task 26 (`docs/tasks/task-26-antecedents-from-archives.md`) is a document only: the Guardian and NYT terms forbid storing and AI use, so antecedents will come from the own database and possibly GDELT.

Task 34 (front-end audit, `docs/tasks/task-34-frontend-direction.md`): T1 (fixes F1 to F10) and T2 (story header) are merged on 2026-12-20 (`fed5af7`, verified: vitest 77, Playwright 122, build clean; the Netlify deploy is Javier's). T3 to T6 (new direction: Home with live stories, story time line, palette and font, Sources by country) wait for his answers to the four questions in the document. Task 33 (free hosting, design A, `docs/tasks/task-33-free-hosting.md`): the publish stage is merged on 2026-12-20 (reviewed by Opus, findings fixed, 556 tests), off until Javier sets the three Cloudflare secrets; it reads 5.3 MB of Neon per publish (measured, synthetic bench), default cadence 90 minutes. Not built yet: the Cloudflare Worker that serves the snapshots, the D1 database and token (Javier's account), the Netlify rewrite, the slimming migration, the section measurement query.

Task 35 (`docs/tasks/task-35-cloudflare-worker.md`): T1 to T4 and the fixes of the Opus review are merged on 2026-12-20 (`72e10d1`; Worker 81 tests, conformance test against FastAPI, local smoke, 556 backend tests; verified by Haiku). The Worker was deployed on 2026-12-22 to `https://now-api.newsofworld.workers.dev` (`/health`: 503 `empty`, checked). `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_DATABASE_ID` and `CLOUDFLARE_DEPLOY_TOKEN` are set; `CLOUDFLARE_D1_TOKEN` is held back until 2027-01-01, because adding it turns publishing on at once (the worker still reads Neon today, so section 5.1 of the document is wrong about that). Nothing points Netlify to the Worker yet. Known gap until T6: `/read` returns 404, so the reader button fails. Pending: Javier adds the D1 token (step 4 of section 9), T5 (first publish), T6 and T7 (front end), T8 (Netlify rewrite), T9 (destroy Fly).

Merged on 2026-12-22 (`integration-36`; 621 backend, 82 Worker, 91 vitest, 173 Playwright, gitleaks clean, verified by Haiku): the fixes of the audit (`docs/tasks/task-36-audit.md`; backend ones reviewed by Opus, front-end ones and the wire count only tested), the retention review fixes (`docs/reviews/retention-purge-review.md`), `wire_outlet_count` in the API, the 404 page, T6 and T7 of Task 35, the health alert workflow (`docs/deployment.md`), actions pinned by SHA and the section query of Task 33. Pending: Javier deploys Fly and Netlify and checks the alert mail; T8 (`task-35-t8`) after the first publish; the redesign (Task 34 T3 to T6; answers 2026-12-22: cool grey paper, Newsreader, live stories first, one line animation); status page and related stories (branch `task-42-43-design`, open questions there).

Merged on 2026-12-30 (pull request #1): context dossiers (`/context`) and the entry screen (`docs/superpowers/specs/2026-12-29-now-entry-screen-design.md`), which replaces Home, Digest, story and reader with one screen fed by static files. Its publish job is **off** (`NOW_PUBLISH` unset). The feed terms review (`docs/reviews/feed-terms-review.md`) is done and applied to the registry; the open points before publishing are in `docs/deployment.md`. Review, decisions and accepted limits: `docs/reviews/entry-screen-review.md`. Netlify builds without news files. The same merge brought the Newsreader headlines, the text-style filters and the approved design and plan of timeline drafts (`docs/superpowers/plans/2026-12-30-timeline-drafts.md`, with the current events portal). 

Merged on 2026-12-30 (pull request #2): the timeline drafts job (`python -m now.drafts`, kit for a private repository in `ops/drafts/`), reviewed by Opus with its findings fixed, **never run live**; Wikipedia's terms are not read yet (`docs/reviews/feed-terms-review.md`). Also a `ws` override in `cloudflare/` for an npm audit advisory (remove it once wrangler ships a fixed one).

Merged on 2026-12-31 (pull request #3): the timeline draws only facts; a dossier still records its gaps (change asked by Javier, design documents updated).

Merged on 2026-12-31 (pull request #4): the Cuba dossier is publishable (every link opened by Javier, E6 replaced by an open source, CC BY-SA 4.0). Its export is committed in `frontend/public/context`, so the Netlify build of `main` shows it; the news files are still missing there.

**Published on 2027-01-01 (UTC):** the static site is at `https://now-site.newsofworld.workers.dev` (`NOW_PUBLISH=true`, set by Javier; first run 3,293 items from 102 of 105 feeds; `un-news` 404, `times-of-israel` 403, `independent-world` 429). `NOW_SITE_URL` set by Javier on 2027-01-01 for the scheduled runs. The worker and the API stay paused.

Merged on 2026-12-31 (pull request #6): a drafts dry run prints each group's headlines. The private repository `newsofworld-drafts` exists with the workflow (manual runs only) and its first live dry run on 2027-01-01 (UTC) gave one precise article in ten groups (3,303 items, 51 groups qualify; none for the three Chilean groups).

Merged on 2027-01-01 (pull request #7): the first real drafts run dated 2026 reactions in 2024 and 2025; `now.wiki` now drops a yearless date when two readings are possible (Opus review, findings fixed, not re-reviewed, not run live since).

Merged on 2027-01-01 (pull request #8): the drafts log counts the chosen milestones it drops and why; El Espectador's feed address changed; seven feeds that brought nothing were removed (131 feeds). **Purge their stored rows before resuming the worker** (`docs/RESUMING.md`).

Merged on 2027-01-01 (pull request #9): a milestone whose line repeats a source is asked for again once and, failing that, kept with the line to be written; such a dossier is not publishable (`docs/tasks/task-47-rejected-lines.md`; Opus review, findings fixed, not re-reviewed, not run live).

Merged on 2027-01-01 (pull request #10): the first run with that rewrite kept 5 milestones but recovered 0 of 4 lines; the drafts log now says what became of each rewrite (numbers and error types only; not reviewed). Cause still open.

Next: Phase 2 (information graph and "how we got here" chains; no written plan yet, ask first), the language filter for the news. Task 6 labelling is done: pairwise F1 0.896 on 115 labelled articles, so the 0.78 clustering threshold stays (detail in `docs/HANDOFF.md`). **Read `docs/HANDOFF.md` first** (state, decisions, pending items, sandbox pitfalls, how to work) and then `docs/reviews/phase1-ledger.md`. Keep this paragraph and the ledger current in the same change as every merge. The strategy was decided in `.claude/skills/elegir-estrategia-desarrollo/references/casos.md`.

## Core idea

A news story is a collection of earlier events. Each story shows 3 to 5 real, linked antecedents ("How we got here"), with a cap and an "end of the road". No infinite scroll.

## Invariants (non-negotiable)

- The repo **contains no third-party article text**. Only metadata, cited summaries and links. Reader mode is on demand and transient.
- Every AI-generated context claim links to a real article. Without support: "no source", or fewer nodes. Never invent an antecedent.
- Antecedents are chosen among retrieved candidates; the LLM cannot add anything that is not among them.
- No single left-right score for sources: a descriptive editorial profile with provenance.
- A story counts **distinct** sources: what is republished from one wire counts once.
- AI keys live only in the backend. What the user reads is never sent to an LLM. The AI provider (Gemini or DeepSeek) is interchangeable behind an adapter.
- Ingestion is idempotent and is also tested under concurrency (two processes on the same URL).
- Code license: PolyForm Noncommercial 1.0.0. Documentation and source registry: CC BY-NC-SA 4.0.

## Working mode

- Small, bounded task: go straight in, with tests; the decision goes in the commit.
- **Large task** = touches the DB schema, the public API, the source registry or legal policy, or more than one module. For those, first a document in `docs/tasks/` with the user's literal spec.
- Every change to ingestion, data or source policy goes through a risk review done by someone other than the author.
- For the interface: `DESIGN.md` before writing components; design skills in `docs/SETUP-SKILLS.md`.
- Do not build plans or propose solutions that were not asked for: ask whether they are needed.
- **Before starting a new task, fix all open findings from the reviews** (critical, important and minor). They are not left for later (instruction from Javier, 2026-12-09). What cannot be fully closed becomes an accepted limit, written in the report and in the ledger.

## Models (token economy)

Javier's usual scheme: Opus orchestrates, Sonnet executes, Haiku runs tests. **In NOW the main model is Sonnet** (orchestrates and executes), because this is a portfolio project and not a product, and spending few tokens is prioritized. Haiku stays for tests. Exception: the **final review of the whole branch is done by Opus** (Javier asked for it). Beyond that, do not escalate to Opus unless asked. Chosen execution: native (one session implements all the plan's tasks).

## Language

The repository is written in English. Conversation with Javier is in Spanish.
