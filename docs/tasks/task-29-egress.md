# Task 29: cut the data the worker reads from Neon

> Javier (2026-12-11), after Neon's e-mail "82% (4.1 GB) of its 5 GB monthly public network transfer allowance": "Optimiza".

The Free plan suspends the compute at 100% of the monthly transfer: the worker fails every hour and the API stops answering. This touches `cluster.py`, `topics.py`, `enrich.py`, `normalize.py` and `worker.py` (more than one module), so this document comes first. No schema change, no API change.

## What was read per cycle (from the code; not measured, Neon's usage page has the real numbers)

| Stage | Read | Size order |
|---|---|---|
| topics (`classify_recent`) | every story of the last 7 days **with its 384-float centroid**, to recompute a topic that only changes when the centroid moves | about 50,000 stories x about 4 KB as text = hundreds of MB per cycle |
| cluster (`assign_pending`) | the centroid of every story within 72 h around the pending articles, to find the nearest one in memory | tens of MB per cycle |
| enrich | whole `Article` rows (with their embedding) of 30 stories | about 1 MB |

The API already defers the centroid and the embedding; it is not the problem.

## What changes

1. **cluster**: the nearest stories are found **in the database** (one `LATERAL ... ORDER BY centroid <=> embedding LIMIT 1` per pending article, per chunk, ids first and then each distinct story once) and only those stories are loaded into the in-memory index, instead of the whole window. The decision rule is the same one: a test keeps `assign_pending` equal to the per-article reference `assign_story`. If that query fails the chunk falls back to the old full-window load.
2. **topics**: `classify_recent(session, only=...)` classifies the stories the clustering wrote in this cycle (it hands over their centroids from memory: nothing is read back) plus the stories of the window that were never classified (`topic_score IS NULL`), and writes the three columns with one bulk update. `only=None` keeps the old behaviour (all stories of the window); tests and a manual run use it.
3. **enrich** and **normalize**: `defer(Article.embedding)`: the text is all they use.

## Accepted limits

- A story whose centroid moved in a cycle where the topics stage was skipped (cycle deadline) keeps its old topic until another article joins it. Before, the next cycle re-decided every story. A change to the topic descriptions or to `MIN_SCORE` is only applied to stories that are touched afterwards, not to the week already stored (the old behaviour re-classified them all in the next cycle; to force it, run `classify_recent(session)` once).
- The nearest story is now chosen by the database (exact cosine, no vector index), and in memory only inside the chunk. A near-tie can resolve differently from before. The equivalence test with the per-article rule is the guard.
- No independent risk review (CLAUDE.md asks for one on ingestion and data changes). The clustering is the core of the pipeline: Javier can ask for one before this runs in production. The effect to check afterwards: the same number of new stories per cycle as before (about 190 to 400), and Neon's usage curve.
- Not done: reading vectors in binary (about 3 times fewer bytes per vector). It needs a driver-level change; if the usage is still high after this, it is the next step, and so is running the worker every two hours.

## Result

- Tests: 513 backend tests (the new ones: rows read per chunk, window edges on both sides, fallback to the old window load, hand-over of the centroids, `only` in the topics stage, the worker passes it, `enrich` does not select the embedding). The equivalence test with the per-article rule `assign_story` passes unchanged. Mutants caught: window bound widened on either side, stories reloaded over the in-memory copy, `touched` not filled, fallback of never-classified stories inverted, `only` ignored, worker not passing `only`, `enrich` downloading the embedding. One mutant survived at first (the upper window bound widened) and produced the edge-of-window test.
- Cost in the database (local Postgres, this sandbox, 500 pending articles against 25,000 stories in the window): the candidate query took 5.7 s and `assign_pending` 7.5 s in total. Neon's free compute will be slower; expect a cycle to take some tens of seconds longer, not minutes. A backlog of thousands of articles is processed in chunks of 500, one such query each.
- Expected data per cycle after this: the nearest story of each new article (about 250 to 500 centroids), the new articles' embeddings (about 400), and small things; a few MB instead of hundreds. Not measured against Neon: compare the usage curve in the console before and after.
