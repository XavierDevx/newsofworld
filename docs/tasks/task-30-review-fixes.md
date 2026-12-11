# Task 30: fixes from the independent Opus review of Task 29

Javier ordered the review ("Haz las validaciones con opus") when Task 29 was merged (2026-12-11, `0fa640b`). No Critical finding. One Important and several Minor ones; all are fixed here, the rest is an accepted limit. No schema change. The public API only gets a cache in front of two endpoints (the answers are the same, up to the TTL).

## Findings and what was done

| Finding | Fix |
|---|---|
| **Important**: the clustering was not equivalent to `assign_story`. Keeping only the single nearest story per article lost the second nearest when an earlier article of the same chunk moved the first one away (article A would have joined S2, the database gave only S1). | `_candidate_stories` returns **every** story of the window whose similarity to the article reaches the threshold (a hair of slack, `_SIM_SLACK`), not one. A story below the threshold for an article can only take it during the chunk if another article moved it, and then it is already in the index. Test with explicit vectors (S1, S2, A, B) for the demotion case. |
| Topics fallback (stories with `topic_score IS NULL`) re-downloaded the centroids of stories already handed over in `only` (about 0.65 to 1.35 GB a month). | `classify_recent` writes `only` first and then reads the NULL-score stories; the ones just written are excluded. Test that a story in `only` is not read again. |
| New articles' embeddings were read again in the cluster stage (about 1.35 GB a month). | `embed_pending(session, store)` fills `store` and the worker passes it to `assign_pending(..., embeddings=store)`; only ids missing from it are read. Test with a statement spy (only what a SELECT returns counts). |
| **API**: `ranked()` loads the whole window (stories, articles, summaries) on every `/digest` and `/stories` request: tens of MB per request, the largest consumer left. | In-process TTL cache per `(hours, limit, section, sort)` using the injected clock. `Settings.api_cache_s` from `NOW_API_CACHE_S` (default 300 s, `0` = off, finite and not negative). The worker writes once an hour, so five minutes of staleness is invisible. |
| `/read` selected the article vector it never uses. | `defer(Article.embedding)`; test that no SELECT of the request returns it. |
| Minor: the fallback to the old window read was silent. | Counted per cycle and reported in `CycleReport.notes` (JSON line of the cycle), plus the log warning. |
| Minor: the deadline was checked after the chunk had been read. | Checked before reading each chunk (the answer is reused for its first article, so `should_stop` is still asked once per article). |
| Minor: `_Index` growth untested; rollback test used a fake error; deleted story ids in `only` could raise `StaleDataError`. | Tests for growth with capacity 1 and for a real failing statement (`SELECT 1/0`); the topics write is a Core bulk UPDATE, which ignores ids that no longer exist (test). |

## Accepted limits

- If the topics stage fails or the process is killed after the clustering wrote, those stories keep their old topic until another article touches them (their `topic_score` is not NULL). Before Task 29 the next cycle re-decided all of them.
- A change to the topic descriptions or to `MIN_SCORE` only reaches stored stories as they are touched; to apply it to the week already stored, run `classify_recent(session)` once.
- The API cache is per process: a restart or the second machine starts empty, and a story appears up to `NOW_API_CACHE_S` seconds late. `/stories/{id}` is not cached.
- Not done: binary or half-precision vectors, API pre-selection of the window in SQL, worker every two hours. They are the next steps if Neon's usage page still shows too much transfer.

## Result

- 527 backend tests pass (7 new tests for the cluster fixes, 3 for topics, 4 for the API cache, 1 for settings, 1 for the worker, 1 for `/read`). Mutants caught: threshold filter removed or loosened, rollback removed, fallback not counted, deadline pre-check removed, embeddings hand-over ignored (cluster and worker), notes not wired, cache always off or never expiring or ignoring the sort, settings check removed, `/read` without `defer`.
- Not measured against Neon (the sandbox cannot reach it): the proof is Neon's usage page.
