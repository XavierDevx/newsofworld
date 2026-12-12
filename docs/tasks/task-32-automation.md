# Task 32: summaries for what the digest shows, a longer API cache, quiet hours

Javier, 2026-12-12 ("Haz los tres") after a review of how the pipeline behaves. Three small changes, no schema change, no API change.

## Evidence (read from the cycle logs and Neon's own API, not guessed)

- Neon Free: 4.923 GB of 5 GB used on 2026-12-12 19:10 UTC (`describe_project` of the Neon connector; the consumption endpoints are not open to the Free plan). One worker cycle costs 1.38 MB (reading before and after the 19:00 cycle); the API cost nothing in an hour without visits. The 3 MB/hour of the previous evening included visits.
- 40 consecutive cycles, all successful. Each tried 30 summaries and wrote about 0.5: the 30 biggest stories of 72 hours were re-checked every cycle (already cached), so the new stories the digest shows did not reach a slot.

## What changes

1. **Summaries** (`worker.enrich_candidates`): the candidates are stories of two or more articles (a summary of one article is no context) with no summary or with a summary older than their last article, biggest first, newest breaking ties, limited by `NOW_ENRICH_LIMIT` (30). Stories made only of sources outside the registry are left out (`enrich_story` never summarises them and they would hold a slot for ever). A rebuilt summary is stamped again (`created_at = now()`), or it would be picked every cycle.
2. **API cache** default 300 s to 3600 s (`NOW_API_CACHE_S`): the worker writes once an hour, so an hour is the longest a list can be stale. Needs the API deployed (`fly deploy --ha=false`); setting `NOW_API_CACHE_S` on Fly is not needed.
3. **Quiet hours** (`.github/workflows/worker.yml`): a `gate` job decides before the `production` environment is touched; 03:00 to 10:00 UTC (midnight to 7 am in Santiago in summer) skips the cycle. Repository variable `NOW_QUIET_UTC` (`start-end` in UTC hours, end excluded, wrap-around allowed, `off` disables); a manual run with `force` ignores it. Works from `main` at the next trigger. Chile leaves summer time in April: move the window then.

## Accepted limits

- The summaries now make up to 30 model calls per cycle (before about 0.5) until the backlog of multi-article stories is covered, then the new stories per hour. Cost is small with the lite model; if the provider's rate limit answers 429 the retry of Task 23 applies and the stories are tried again next cycle. A story whose summary always comes back empty is retried every cycle and holds a slot; none has been seen.
- A list can be up to an hour behind the database (cache), and the site gets no new stories in the quiet hours.
- Cycle skipped by the gate shows as a green run with a skipped `cycle` job.

## Result

Tests: 537 backend tests (new: candidates needing a summary, restamping on rebuild, cache default). The gate's hour logic was checked for the plain, wrap-around, `off` and unset cases.
