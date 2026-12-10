# Task 20: where a cycle spends its time, and a deadline that still prints the report

## Javier's literal request (2026-12-10)

> "Si, toma ambos. Revisa de cuanto fue el ciclo y tomemos estrategias para la ingesta."

("Both" = my two proposals: log the start and duration of every stage, and cut the cycle in time so it still prints a report.)

## What happened (the run that prompted it)

Started by the outside clock at 01:29 UTC on 2026-12-10, the first cycle with 127 sources. The job was cancelled at the 45-minute limit (44 min in the worker step) and printed no report. The log showed 20 min of ingest and normalize, 1 min of embeddings (81 batches, about 2,600 articles) and then 23 minutes without one line until the cancel. Which stage ate those 23 minutes is not known: the worker logged nothing between stages. The previous full cycle (92 sources, 3,331 articles of first backlog) took 37 minutes.

## Decisions (mine; Javier agreed to both)

1. **Every stage is logged** (start, seconds in) and its duration goes into the final JSON (`timings`). Loops that can run long also log progress: ingest every 25 sources, clustering every 250 articles, summaries every 10 stories.
2. **A cycle deadline** (`NOW_CYCLE_DEADLINE_S`, default 38 minutes; the job limit is 45 and setup takes about 1.5). It does not make the cycle fail: past it, **nothing new is started** and the report says what was left in `skipped` (not in `errors`, so the run stays green; nothing is lost, the work stays pending and the next cycle takes it). Exactly:
   - Ingest, normalize and embed always run (they are bounded and everything after depends on them). Ingest's own budget is the smaller of 20 minutes and the deadline.
   - Clustering stops **4 minutes before the deadline** (`CLUSTER_RESERVE_S`), so the topics and the summaries still get their time. The articles it did not reach keep no story and are picked up next cycle (`cluster: N articles left for the next cycle`).
   - Topics and summaries are not started once the deadline has passed (`topics: deadline passed, not started`), and the summaries stop between two stories (`enrich: 1 of 2 stories not tried`).
3. A cycle that is cut every time would pass unseen with a green run, so `skipped` is in the report that every cycle prints; watch it in the log (docs/deployment.md).

## Built

`now/worker.py` (stage timing, the deadline, `timings` and `skipped` in `CycleReport`), `now/cluster.py` (`assign_pending(should_stop=...)`, progress), `now/ingest.py` (progress), `now/config.py` (`NOW_CYCLE_DEADLINE_S`, must be positive).

## Found on the way: the worker tests expired with the calendar

The feed fixtures are dated 2026-12-08 and the worker reads the real clock (it drops items older than 30 days and only classifies and summarises the last 72 hours). Six tests (`test_worker_e2e`, `test_hardening_llm`) would have gone red at 10:00 UTC on 2026-12-11, and CI with them. They now run at a fixed moment (`tests/helpers.py: freeze_app_clock`, an autouse fixture). Checked by running the suite with the app's clock moved ten days ahead: these tests pass, three others fail only because the experiment moved the app's clock and not the one their own data is built with (`test_ingest`, `test_topics`: they seed relative to the real clock and are fine in reality).

## Tests

423 backend tests (8 new): the report holds a timing per stage; a cycle past its deadline skips what it should, reports it, stays green, and the next cycle finishes the work; the summaries stop between two stories and the next cycle does the second; the clustering stops inside the reserve; `assign_pending` stops when asked and loses nothing; the setting is read and validated. Mutation-checked: clustering ignoring the stop, topics and summaries never skipped, summaries ignoring the deadline, timings not stored, a reserve of zero: all caught (the last one needed one more test).

## Accepted limits

- The embeddings stage has no deadline: 2,600 articles took a minute, but a backlog of tens of thousands would not stop at it.
- A single LLM call that hangs is bounded only by the HTTP client's timeout, not by the deadline.
- Which stage was slow in the cancelled run is still not known; the next runs will say.

## Ingestion strategies (1 to 4 built in Task 21, `task-21-ingestion-speed.md`; 5 not chosen)

Where the time can go, from the code: the feeds are fetched one after another (a slow host holds up the rest, up to 60 s each); every new article is written with its own savepoint and about five round trips to the database; clustering asks the database for the nearest story once per article, again one round trip each, from a GitHub runner to Neon. A backlog makes all three grow with the number of new articles.

1. **Only keep what the product shows.** `MAX_ITEM_AGE_DAYS` is 30; the oldest view is the week. Dropping items older than 8 days at ingestion cuts the first backlog of every new source by about three quarters. One constant; changes what is stored.
2. **Cluster in memory.** Load the stories of the 72-hour window once, find the nearest by matrix product, update centroids in memory in the same oldest-first order and write in bulk. Removes the per-article round trip, the part that grows with the backlog. Needs care to stay equivalent to the sequential result (the clustering evaluation set guards it).
3. **Write each feed in one statement** (a multi-row insert) instead of a savepoint per item, falling back to one by one if the batch fails (keeps "a bad item does not roll back the others").
4. **Fetch feeds in parallel** (a small thread pool, 8 to 16, the per-domain wait kept behind a lock) and write from one thread. Cuts the fetch time several times and stops one hanging host from costing a minute for everyone.
5. **Poll slow sources less often** (a per-source interval from how often its feed changed). Fewer requests, at the price of slower news from those sources.

My order: 1 first (trivial), then 2 and 3 if the timings say clustering and writes dominate, 4 if the fetch does. 5 is only worth it if the number of sources keeps growing.
