# Task 27: fixes from the independent review of Tasks 20 to 25

> Javier (2026-12-10): "Revisa y haz todo lo que puedas, luego explícame paso a paso lo que debo hacer." (after agreeing to an independent review of Tasks 20 to 25 and the Home update before switching retention deletion on.)

This task touches the database schema (migration 0005) and the source registry (a new optional field), so it is a large task: this document comes first. The reviewer for `retention.py`, `ingest.py` and `cluster.py` was a separate Opus agent with a clean context (report OPUS-1..7). A second reviewer covered the worker, the LLM retry, the new sources, the evaluation sample and the Home (report SNT-*, results in the ledger).

## Findings from the Opus review and what was decided

| ID | Severity | Finding | Decision |
|---|---|---|---|
| OPUS-1 | Important | `_expired_stories` took the 8,000 oldest stories past 8 days and applied the per-outlet keep time in Python. Stories kept 30 or 90 days are always the oldest rows, so once 8,000 of them pile up no 1-outlet story is ever reached: everything would be kept about 90 days. | Fixed: the keep time is applied in SQL (a `CASE` built from the rules) before the limit. Regression test with a tiny batch. |
| OPUS-2 | Important | Items with no date, or dated more than a day ahead, take `published_at = now` at fetch time. After retention deletes them they are fetched again as "today's news", every 8 days. The 8-day age cut only protects items with a real date. | Fixed: migration 0005 adds `deleted_urls` (a 16-byte hash of the canonical URL and `deleted_at`). Retention writes a tombstone for every deleted article in the same transaction; `store_items` skips tombstoned URLs; tombstones older than 30 days are removed. Accepted limit: an undated item still listed in a feed 30 days after its deletion comes back once. |
| OPUS-3 | Minor | Retention also deletes loose articles (never clustered) older than 8 days even when embedding or clustering failed that cycle, so events that would have become 30- or 90-day stories are lost. | Fixed: loose articles are deleted only when the embed and cluster stages of the same cycle finished without error and without leaving a backlog older than the shortest keep time. |
| OPUS-4 | Minor, but it also changes the main count | Several feeds of one outlet count as several outlets (`elpais`, `el-pais-ciencia`, `el-pais-salud`; `guardian-world/-sport/-culture/-science/-health`; `bbc-*`; `nyt-*`; `npr-*`; `latercera` and `culto-latercera`; `infobae` and `infobae-deportes`). A story covered by two sections of one outlet read as "2 distinct sources", appeared as 2 outlets in a list row and was kept 30 days. | Fixed end to end: an optional `outlet` field in the registry (the id of the outlet's main feed; default: itself), stored in `sources.outlet` (migration 0005), used by the distinct-source count, the outlets in a list row and retention. Editions of one brand in different countries (`as-chile`, `as-es`) and different brands of one group stay separate on purpose. |
| OPUS-5 | Minor | The clustering span query bound every pending article id as a parameter: above 65,535 pending articles it fails, every cycle. | Fixed: the span uses the same `WHERE` as the id query. |
| OPUS-6 | Minor, existed before Task 21 | (a) The per-domain limiter spaced request starts but allowed overlapping requests to one host (several feeds share a host). (b) A fetch that never answers blocks the whole ingest stage (the pool waits for it). | (a) Fixed: one request at a time per host and the interval counts from the end of the previous one. (b) Fixed: a fetch in flight longer than `FEED_DEADLINE_S + 45 s` is abandoned and recorded as a timeout; the pool is not waited for; the process exits with `os._exit` when such a thread is still alive after the report is printed. |
| OPUS-7 | Minor | Test gaps (kept stories above the candidate window; undated items; stage failure; NULL centroid; ties). | Added tests for the first three and for the outlet key; NULL centroid and ties are noted as accepted differences (no code path creates a NULL centroid; ties differ only in an undefined pgvector order). |

## Findings from the second review (Sonnet, clean context, report SNT-1..14) and what was decided

| ID | Finding | Decision |
|---|---|---|
| SNT-1 | Section feeds of one outlet are separate sources in the count, the Home and retention (10 more added in Task 22). | Fixed with OPUS-4: `outlet` in the registry; the Home counts outlets (`summarizeSources` skips a feed that has an `outlet`). |
| SNT-2 | Eight Guardian and NYT feeds (four added before the terms were read) still deliver extracts that are stored and sent to the free Gemini tier, while their API terms forbid storage and AI use. | **Not changed: it is Javier's decision** (their RSS terms were not read; excluding the feeds from the LLM path changes what stories get a summary). Options in the ledger and the handoff. |
| SNT-3 | `space-com` and `live-science` never delivered an item (the worker refuses their https to http redirect) but counted as outlets and said "checked (HTTP 200)"; `check_feeds.sh` could not see the downgrade. | Fixed: both entries removed (146 sources), `check_feeds.sh` uses `curl --proto-redir =https` so a downgrade shows as `000 curl-failed`. |
| SNT-4 | The Home manifesto said each profile says how the outlet "describes itself", but every profile is an agent draft that says it is not the outlet's own description. | Fixed in EN, ES and DESIGN.md 5.14 ("how we describe its editorial line"). |
| SNT-5 | "Most covered today" and "ranked by how many distinct sources" are not what the ranking does (it is the trend score: coverage, velocity, quality and a 12-hour half-life). | Fixed: "Top stories today", and the Digest intro says "ranked by how widely and how recently each story is reported". |
| SNT-6 | DESIGN.md still said "independent" in 5.13 and 9, and a wrong redirect target; Task 22 doc had a stale sentence. | Fixed. |
| SNT-7 | Config accepted `NOW_ENRICH_LIMIT=-1`, `NOW_CYCLE_DEADLINE_S` of nan, inf or below the clustering reserve, and a negative or nan `NOW_DOMAIN_INTERVAL_S`. | Fixed with tests (deadline at least 300 s). `NOW_FETCH_WORKERS=0` still becomes 1, now with a warning. A bad value still stops the worker with exit 2 (loud on purpose). |
| SNT-8 | README and deployment.md missed `NOW_CYCLE_DEADLINE_S`, `NOW_EMBEDDER_REVISION`, `DATABASE_URL_UNPOOLED`, `NOW_PRUNE`, `NOW_RETENTION`; the cron minute differed between docs. | Fixed; the docs say the workflow's own schedule and the external clock can both fire and why that is safe. |
| SNT-9 | The exit policy divided by the stories selected, not the ones tried: a deadline stop after 14 failures out of 30 exited green. | Fixed: `enrich_attempted` counts the stories tried; test updated. |
| SNT-10 | No test that the key stays out of messages and logs; no test of `Retry-After` as a date, 0 or nan. | Added. Not changed (accepted): the retry is not bounded by the cycle deadline (about 65 s over per story at worst), 500, 502, 504 and timeouts are not retried. |
| SNT-11 | The evaluation CSV holds title and extract (third-party feed text, git-ignored) and a title starting with `=`, `+`, `-` or `@` runs as a formula in a spreadsheet; the sample is biased towards the system's own groups. | Formula cells are written as text (leading apostrophe) and read back. The bias is accepted and written in `eval/README.md`: pairwise F1 from this sample is an estimate for the grouped events, not for all articles. |
| SNT-12 | Doubtful ownership claims in the new profiles (Nature and Scientific American, Smithsonian, Quanta, Muy Interesante). | Reworded as "to be verified" or removed; not verifiable from here. `who-news` stays `public` (the schema has no intergovernmental type; `un-news` is the precedent). |
| SNT-13 | The workflow pins actions by major tag, not by hash, and passes both LLM keys. | Not changed: a hash cannot be checked from here and the second key is an empty secret when unused. Listed for Javier. |
| SNT-14 | Two retry buttons with the same name on the Home when both blocks fail; no axe on that state; the Home downloads every profile for three numbers. | Retry buttons are named after their block, axe test added. The payload size is accepted (one request per visit, about 150 profiles). |

## Deployment order (this matters)

Migration 0005 only adds a nullable column and a new table, so **the old worker keeps working after the migration**. The new worker needs it. Therefore:

1. Javier deploys the API from this branch (`fly deploy --ha=false`; the release command runs `alembic upgrade head`).
2. Only then is the branch merged into `main` (the hourly worker runs `main`).
3. Only then is `NOW_PRUNE=delete` set.

If the order is wrong the worker fails loudly in its first stage (a missing column), nothing is deleted.

## Accepted limits

- Tombstones live 30 days. An undated item that a feed keeps listing longer returns once.
- Retention counts outlets by the registry's `outlet` key at sync time: a registry change takes effect on the next cycle, for old and new articles alike.
- Clustering equivalence with `assign_story` is checked on synthetic vectors only; differences below about 1e-6 near the 0.78 threshold are possible (float32 matrix against pgvector doubles).
- A fetch that hangs below the abandonment limit still holds its pool slot until it ends.
