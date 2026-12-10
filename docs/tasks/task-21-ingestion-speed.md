# Task 21: ingestion speed

> Javier (2026-12-10): "En las estrategias tomar todas las que recomiendas."

The cycle that ran at 01:29 UTC on 2026-12-10 (127 sources, a backlog of about 2,600 new articles) was cancelled at the 45-minute limit. Task 20 added timings and a deadline; this task removes the work that grew with the backlog. Strategies 1 to 4 of `task-20-worker-timing.md`; strategy 5 (poll slow sources less) was not chosen.

## What changed

1. **Only keep what the product shows** (`ingest.py`, `MAX_ITEM_AGE_DAYS` 30 to 8). The oldest view is the week; one extra day covers an item published late. A new source no longer brings a month of articles that nobody sees. Supersedes the 30-day ruling in the ledger (Hardening F1-F3); an archive item older than 8 days is dropped on every cycle, as the 30-day one was.
2. **Cluster in memory** (`cluster.py`, `assign_pending`). The stories of the window (the pending articles' dates plus and minus 72 h) are read once into a matrix; each article finds its nearest story with one product and updates the centroid in memory, oldest first, exactly as before. Results are written every `CLUSTER_CHUNK` (500) articles with one `INSERT` for new stories, one bulk `UPDATE` for changed ones, one for the articles' story ids, and one commit. `assign_story` (one article, one query) stays as the reference rule. Before: one query and one commit per article. After: about three round trips per 500 articles.
3. **One statement per feed** (`ingest.py`, `store_items`). One `INSERT ... ON CONFLICT DO NOTHING RETURNING canonical_url` per `STORE_CHUNK` (500) items and one for the raw items of the new ones, instead of a savepoint and about five round trips per item. If a statement fails the chunk is redone item by item, so one item that cannot be stored (a lone surrogate, say) is skipped and the rest kept. Items go in sorted by URL so two writers that share URLs take their locks in the same order.
4. **Feeds fetched in parallel** (`ingest.py`, `ingest_sources`, `NOW_FETCH_WORKERS`, default 8). Worker threads only do the network wait (limiter, request, parse); one thread, the caller's, reads and writes the database. `DomainLimiter` is now thread-safe: each caller reserves the next free slot of its host under a lock and sleeps outside it, so requests to one host stay `NOW_DOMAIN_INTERVAL_S` apart. The time budget is checked before each source is started, in the calling thread, as before.

## Measured and not measured

Measured here (local Postgres, almost no network latency, so this understates the gain against Neon): 1,500 articles clustered in 6.5 s one by one and 0.36 s in memory. Against Neon from a runner each round trip costs tens of milliseconds, so the per-article version was the part that grew with the backlog.

Not measured: the effect on a real cycle (the sandbox cannot reach the outlets or Neon). The next cycles' `timings` will say.

## How equivalence is guarded

The evaluation set (`eval/clustering_labeled.csv`) does not exist in the repository, so that test is skipped and cannot guard this change. Instead `test_cluster.py` clusters a synthetic corpus (160 articles around twelve events, noise from 0.15 to 1.1, six days) one by one with `assign_story` and in memory in two cycles with small chunks, and requires the same stories: members, count, first and last dates, primary article and centroid. Two more tests pin the window (a gap above 72 h opens a new story; a late old article does not join a story from days later). Mutants caught: window ignored, upper bound dropped, lower bound dropped, centroid frozen, centroid not normalised, threshold changed, primary never moves, stories not reloaded.

## Accepted limits

- The nearest story among equal similarities is the one with the lowest id (the database picked any); the similarity is float32 in both, so a pair exactly at the threshold could fall on either side of it.
- A crash in the middle of clustering loses at most the chunk in progress (500 articles, seconds of work) instead of one article; the next cycle redoes them.
- Eight fetches at once raise the runner's memory a little (eight feed bodies up to 5 MB each); the embedding model is loaded after ingestion, so they do not overlap.
- A host with many feeds still serialises them at one per interval; the other threads wait on it. The registry has few such hosts.
- Not independently reviewed.

## Tests

Backend 436 (was 423). Ingestion: one statement per feed, chunks, second pass writes nothing, the 7-day / 9-day boundary, three hosts in flight at once (a barrier that only opens if all three are), one worker means one at a time, the limiter under six threads, a failing fetch in a thread is contained and reports only the exception type; the poison-item test now uses a real database failure. Mutants caught: limiter slot not reserved, sequential pool, age 30, no deduplication in the batch, no fallback, raw items for duplicates.

Also found: with the age cut at 8 days, test data dated 2026-12-08 and read against the real clock would have failed from 2026-12-16 (`test_ingest`, `test_normalize`, one test in `test_rereview`). They now use dates relative to now, or the frozen app clock.
