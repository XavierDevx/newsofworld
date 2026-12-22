# Task 36: backend fixes from the audit

Spec (the task as given): "Fix the backend-side findings of the audit [`docs/tasks/task-36-audit.md`, branch `task-36-audit`]. Scope: everything in backend/, cloudflare/, workflows and docs: Important findings on summaries starving (#1), "N republished a wire" count (#5) and outlet counts disagreeing (#6) (backend part; say what the front end needs), Task 35 `curl -sI` checks (#9), uncached /stories/{id} and /sources reads (#10, keep it small), Netlify query-string cache key (#3), and all backend/cloudflare/docs Minor findings. Not in scope: story pages deleted by publish (#4) and NOW_PRUNE. No schema migration or public API shape change."

| Finding | What changed |
|---|---|
| I1 | A summary reads the first 4 and the latest 8 reports. A story checked with nothing new gets its summary date renewed (`created_at` now means "last checked"; no migration). Outdated summaries take at most a third of the slots while stories without one wait |
| I3 | The Worker sends `Netlify-Vary: query`; §5.4 of Task 35 compares two sections |
| I5 | No backend change: the count would be a new API field (question for Javier). The front end should state only the outlet and distinct-source numbers |
| I6 | `coverage` is null unless two **outlets** have a dated report. The front end has to group its timeline by `source.outlet ?? source.id` |
| I9 | §5.4 uses GET (`curl -s -D - -o /dev/null`); the Worker still refuses HEAD |
| I10 | Story pages and source pages are kept in process for `NOW_API_CACHE_S`, at most 200 of each |
| M16 | Documents corrected; the cadence setting is unchanged |
| M17 | The cycle report counts rows too big for D1 (`published.oversized`, and a `skipped` line) |
| M18 | A date more than 10 minutes ahead is replaced by the fetch time (rows already stored keep theirs) |
| M19 | `netlify.toml` answers 404 for a missing `/assets/…` file (unverified on Netlify) |
| M20 | Not done here: `robots.txt` belongs in `frontend/public/` |
