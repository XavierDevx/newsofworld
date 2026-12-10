# NOW: News of World

Read `docs/superpowers/specs/2026-12-07-now-design.md` first. It is the approved design.

## Status

Design approved. **Tasks 1 to 9 of the Phase 1 plan are done (risk review in docs/reviews/phase1-risk-review.md; findings F1-F18, N1-N5, R1-R12, NUEVO-1..7, V1-V5, W1-W4 and the final Opus review (I-1..I-4, M1-M14) fixed, last small round X1-X7 fixed after the reviewer's verification)** (branch `fase-1-nucleo`). Task 10 (`DESIGN.md`) is **approved** (2026-12-09): follow it for every component. **Task 11 (minimal front end, `frontend/`) is done and merged into `main` (independent review FE-1..FE-20 fixed, docs/reviews/task-11-frontend-review.md).** **Task 12 (deployment files and guide: `backend/Dockerfile`, `fly.toml`, `netlify.toml`, worker workflow, `docs/deployment.md`) is done and merged (review DP-1..DP-11 fixed); the first real deployment was run by Javier on 2026-12-09 (Fly API, Neon, Netlify site, worker in Actions) and what it verified is in `docs/deployment.md`, section Verified.** **Task 13 (82 sources in Spanish, English and Portuguese, a section filter World/Chile/Business/Technology/Health/Film & TV by embeddings, and the wide-screen layout; `docs/tasks/task-13-sources-and-sections.md`) is on branch `task-13-sections` with its independent review (T13-1..T13-17) fixed; Javier deploys the API from the branch (migration 0004) and then merges.** **Tasks 15 and 16 (richer list rows, one Digest page with Today/Latest/Week, scrollable section row on phones, summaries in English and Spanish chosen in Settings; `docs/tasks/task-15-lists.md`, `task-16-summary-language.md`) are on branch `task-15-lists-and-summary-language`, built on top of the unmerged `frontend-header-footer-timeline` (header, theme button, footer, coverage timeline); no migration; not independently reviewed.** **Task 17 (loading screen, Home with a manifesto instead of the Sources tab, more sources; `docs/tasks/task-17-home-and-sources.md`) is on branch `task-17-home-and-sources`: the front end is done, the new feeds wait for Javier's `check_feeds.sh` run.** **Task 18 (a Back link on the story and the reader; `docs/tasks/task-18-back-link.md`) is on branch `task-18-back-link`: front end only, not independently reviewed.** **Task 19 (weather in the header; `docs/tasks/task-19-weather.md`) is on branch `task-19-weather`: front end only (CSP and Permissions-Policy change), the real weather services untried, not independently reviewed.** **Task 20 (stage timings and a cycle deadline for the worker, `docs/tasks/task-20-worker-timing.md`) is done and merged into `main`: not independently reviewed; the ingestion strategies in that document are built in Task 21.** **Task 21 (ingestion speed: items kept 8 days, clustering in memory, one statement per feed, feeds fetched in parallel; `docs/tasks/task-21-ingestion-speed.md`) is done and merged into `main`: not independently reviewed, real effect on a cycle not measured.** **Task 22 (the Health section also holds science; `docs/tasks/task-22-health-science.md`) is done and merged into `main`: classifier accuracy unmeasured, new feeds wait for Javier's `check_feeds.sh` run, not independently reviewed.** **Task 23 (the LLM providers wait and retry after a 429 or 503; `docs/tasks/task-23-llm-retry.md`) is done and merged into `main`: not independently reviewed.** **Tasks 24 and 25 (retention by number of outlets, a better clustering-evaluation sample; `docs/tasks/task-24-retention.md`, `task-25-eval-sample.md`) are done and merged into `main`; deletion is off until Javier sets the repository variable `NOW_PRUNE` to `delete`; not independently reviewed. Task 26 (antecedents from outside archives, `docs/tasks/task-26-antecedents-from-archives.md`) is a document only: the Guardian and NYT terms forbid storing and AI use, so the chain will come from the own database and GDELT.** Next: Phase 2 (information graph and "how we got here" chains), the language filter for the news, Task 6 labelling: read `docs/HANDOFF.md` and `docs/reviews/phase1-ledger.md`. The strategy was decided in `.claude/skills/elegir-estrategia-desarrollo/references/casos.md`.

## Core idea

A news story is a collection of earlier events. Each story shows 3 to 5 real, linked antecedents ("How we got here"), with a cap and an "end of the road". No infinite scroll.

## Invariants (non-negotiable)

- The repo **contains no third-party article text**. Only metadata, cited summaries and links. Reader mode is on demand and transient.
- Every AI-generated context claim links to a real article. Without support: "no source", or fewer nodes. Never invent an antecedent.
- Antecedents are chosen among retrieved candidates; the LLM cannot add anything that is not among them.
- No single left-right score for sources: a descriptive editorial profile with provenance.
- A story counts **independent** sources: what is republished from one wire counts once.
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
