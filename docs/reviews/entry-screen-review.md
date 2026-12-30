# Entry screen: final review and decisions (2026-12-29)

Review by Opus of `9ab5fa1..8f468a8` (also the risk review of the ingestion change): no Critical, 8
Important, 10 Minor. Fixed in `3364afd`, except the accepted limits below. CI on that commit: backend,
frontend, cloudflare, api-image and secrets passed; `Workers Builds: newsofworld` fails, as on `main`.

**Terms review done** (2026-12-30, `docs/reviews/feed-terms-review.md`) and applied to the registry: 33
feeds `none`, the rest `title` (the 13 `extract` verdicts too, by Javier's decision). Publishing stays off: see
`docs/deployment.md` before turning it on.

## Accepted limits

- The static host answers a missing asset with status 200; a real 404 would need Worker code. A browser that
  asked mid-deploy can be left with a broken page for up to a day.
- Cloudflare limits come from search results, and no real deploy was run.
- `netguard.py` DNS rebinding (already accepted before).
- ES/EN does not filter the languages of the news (open in the design); the same wire text from two outlets
  shows twice; search ignores the active category; titles open in the same tab; a late event block pushes
  the news down; scroll position on Back was not checked.
- The category of each of the 138 feeds was assigned by hand and is not reviewed.

## Decisions taken while executing the plan

- Pre-flight: T9's files are written even though the terms review (T2) is pending, with publishing off (NOW_PUBLISH unset) — nothing runs without it — cost: a workflow file to delete if the review says none
- Task 1: fixed the drift by capping fastapi <0.170 (the Worker matches the deployed, pinned 0.166 API; 0.170 adds HEAD) — neither Allow is wrong for its own server — cost: a newer FastAPI needs the Worker updated first
- Task 3: the 19 science feeds go to 'salud' and the filter reads 'Salud y ciencia' (the old app listed science under Health, Task 22; the design has no science category); car sites go to 'tecnologia' — no category of their own — cost: moving feeds in sources.yaml
- Task 4: sources.json also carries ownership, editorial_line and provenance — the Sources page must keep showing the descriptive profile with its provenance (CLAUDE.md invariant) — cost: a few KB
- Task 5: a feed that hangs past its own deadline is bounded by the job's timeout-minutes (Task 9), not by a second watchdog as ingest has — simpler — cost: one stuck feed loses that run, and the next run publishes
- Task 6: tests of the old Home in app.spec.ts fail from here until Task 8 removes that screen; the task's gate is entry.spec + unit tests — cost: none after Task 8, which runs the whole front-end suite
- Task 7: search() takes the outlet names as a parameter and everything() holds the loaded files five minutes — the rows carry ids, not names — cost: none
- Task 7: the event block shows on every filter, and a search replaces block and list — the design puts the block on top of the one screen — cost: moving one line in Entry.tsx
- Task 7: the search box is shown on / only, and draft exclusion stays where it is tested (context export and build guard); the block labels a draft in previews — cost: none
- Task 8: the search box stays on / only and the header holds a gear for Settings (no page names) — cost: none
- Task 8: app, audit, fixes-content, fixes-layout, stale, story-header and reader-off specs are deleted; their tests of retained behaviour (header, theme, language, CSP, service worker, offline, keyboard, axe, loading, weather, sources) moved to shell.spec.ts — the files were built on the removed API mock — cost: a retained behaviour left untested; the final review should look
- Task 8: static JSON is given up on after 15 s, keeping audit finding I7 — cost: none
- Task 8: netlify.toml and the Vite /api proxy are left as they are — the old pipeline's removal is outside this design — cost: dead config
- Task 9: Cloudflare limits come from search results because developers.cloudflare.com is outside the network policy; schedule stays every two hours — cost: deploys refused some day, seen as a failed run
- Task 9: _headers and SPA fallback verified with wrangler dev locally; a real deploy was not run (no credentials, and publishing is Javier's) — cost: a surprise on the first run
- Final: I5 — a source with no news_use now publishes title and link only; "extract" is set after its terms are read — this changes the plan's default — cost: no excerpts appear until the review marks sources
- Final: M1 — the host still answers a missing asset with status 200; a real 404 would need Worker code — cost: a broken page for up to a day in the browser that asked mid-deploy
