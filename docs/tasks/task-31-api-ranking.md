# Task 31: the API stops reading the whole window to rank a list

Javier, 2026-12-11 ("Aplica mejoras") after Neon's usage page showed 4.77 GB of 5 GB. Builds on Task 30 (branch `task-31-api-ranking` starts from `task-30-review-fixes`; merge 30 first). Only `api.py` and its tests change. No schema change; the lists answer exactly what they answered before.

## What was measured (not estimated)

A local Postgres seeded like production (20,000 stories and 30,000 articles in 7 days, 142 MB; Neon says 137 MB) behind a small proxy that counts the bytes the database sends. Synthetic data, but the sizes are real.

| Request | Before | After |
|---|---|---|
| `/stories` (world, 7 days, 50 rows) | **18.2 MB** | 0.87 MB |
| `/digest` (world, 24 h, 20 rows) | 2.6 MB | 0.89 MB |
| `/digest?section=sport` | 0.44 MB | 0.22 MB |
| `/stories?sort=recent` | about 18 MB | 0.07 MB |

A worker cycle with 360 new articles (new stories in the window, each of its 138 sources polled): Task 29 code 4.4 MB (cluster 2.5, topics 1.1, rest 0.7); Task 30 code **0.8 MB**. The cycle numbers confirm the earlier estimate; the API figure was the surprise: one uncached `/stories` was worth about four worker cycles, which is also the likely source of the small rise (4.75 to 4.77 GB) seen after Task 29 was deployed.

## What changes

`ranked()` used to load every story of the window with all its articles and summaries, score them all in Python and return the best 20 or 50. Now:

- **trend order**: the database computes, per story, an **upper bound of its score** from three aggregates (article count, first and last article date): `log2(1+articles) * (1 + min(articles/span, cap)/cap) * best_quality * 0.5^(age/12h)`. It is a true bound: the independent sources are at most the articles, the quality at most the best weight, and the velocity and the age are the score's own terms. Stories are visited from the highest bound down, in batches (`max(4*limit, 100)`), scored exactly in Python as before, and the visit stops when the `limit`-th best exact score is strictly higher than the bound of the next unseen story. So the result is exactly the old one.
- **recent order**: it never depended on the score; the database orders by last report and cuts at `limit`.
- `create_app(..., exhaustive_ranking=True)` keeps the old full read; the tests compare both on a random world (450 stories, all sections, both sorts, batches 4, 9 and the default). `ranking_batch` exists for the same reason.

## Accepted limits

- A very large pile of stories whose bound is high but whose score is low (many articles of one wire) makes the visit go on for more batches; it is still bounded by the window and each page is one SQL query. In the seeded world nearly every list stops in the first batch.
- The aggregate is computed by Neon's compute on every miss (CPU, not transfer). The list cache of Task 30 (`NOW_API_CACHE_S`) keeps this to a few queries per key every five minutes.
- Worst case without any traffic shaping: every key requested continuously costs (keys x 288 misses/day x about 0.5 MB), well under a gigabyte a month for a handful of keys; before this task one key cost 5 GB a day.
- Not done and not needed by these numbers: binary vectors, worker every two hours. Halving the cycles is still the simplest lever left (a cron-job.org setting, Javier's).

## Result

- 532 backend tests (5 new: equal lists vs the exhaustive read over a random world with three batch sizes, articles actually read well under half the window, a story with eight independent sources hidden behind many wire stories, a burst of reports behind slower stories of the same size, plus the helper changes). Mutants caught: best quality ignored, source count capped, velocity left out of the bound (needed a case where tie order hides the burst), stop condition removed or turned always-true, age factor changed, `recent` cut one short, exhaustive switch inverted. Two survived at first and produced the last two tests.
- Not measured against Neon itself; the usage page is the proof.
