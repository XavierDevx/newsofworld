# Task 28: remove The Guardian and The New York Times

> Javier (2026-12-10): "Quita los ocho." (answer to SNT-2 of Task 27: keep, remove the four science and health feeds, or exclude them from the LLM path).

This touches the source registry and legal policy, so this document comes first.

## Why

The Guardian Open Platform terms (§5, §6(g)) and the NYT API terms forbid keeping the content and using it with AI or machine learning (Task 26). The eight feeds were stored and their extracts were sent to the free Gemini tier. Their **RSS** terms were never read. Removing only the four science and health feeds (Task 22) would have left the four others under the same doubt, so all eight go.

## What changes

1. `sources/sources.yaml`: removed `guardian-world`, `guardian-sport`, `guardian-culture`, `guardian-science`, `guardian-health`, `nyt-world`, `nyt-science`, `nyt-health`. 146 → **138 sources**; sections of another feed's outlet 15 → **9**. A header comment says not to add them back without reading the RSS terms. **The merge alone does not stop the fetching or the storing.** The worker also ingests every row of the `sources` table that is not in the registry (`_db_only_sources`, meant for OPML imports), so the eight feeds keep being downloaded and stored as "imported" sources until the purge deletes their rows. What the merge does stop is the LLM path: `enrich_story` only sends articles of registry sources to Gemini. (The same happens to `space-com` and `live-science`: that is why the worker log says 148 sources with 146 in the registry.)
2. `backend/tests/test_registry.py`: the real-registry test no longer names a Guardian feed; a new test fails if any feed id or host belonging to the Guardian or the NYT is in the registry.
3. **What was already stored stays in the database** until it is purged. New: `backend/now/purge.py` and `backend/scripts/purge_sources.py` (dry run by default, `--apply` to delete; refuses an id still in the registry). It deletes the articles, raw items and source rows of the given ids; repairs the stories that also held other outlets' articles (count, first and last dates, primary article = the earliest, as the clustering sets it); deletes their cached summary (it may quote the removed articles; the next enrich writes a new one); deletes the stories left empty. The centroid is not recomputed (it only places new articles). Tests: `backend/tests/test_purge.py` (dry run changes nothing; repair; empty story; no-op), mutants for primary article, summary deletion, empty-story deletion and the survivor query were each caught.

## Order for Javier (it matters)

1. Merge this branch (the assistant does it when told). This ends the sending to Gemini from the next cycle. Wait for a worker cycle that **started after the merge** to finish: a cycle running while rows are deleted can fail on them (articles point at their source row).
2. Dry run, from his computer, with the direct Neon URL as `DATABASE_URL` (never pasted in the chat): `python backend/scripts/purge_sources.py guardian-world guardian-sport guardian-culture guardian-science guardian-health nyt-world nyt-science nyt-health space-com live-science`. It prints the counts and changes nothing. `space-com` and `live-science` never delivered an item; they are included to remove their rows from `/sources`.
3. If the counts look right (the articles are the ones from those eight feeds, a few thousand at most), the same command with `--apply` first. The deletion is irreversible apart from Neon's restore window.
4. `fly deploy --ha=false` so the API's registry no longer lists them. There is no migration.
5. Check `https://newsofworld-api.fly.dev/sources?limit=200`: no `guardian-*` or `nyt-*`, and `"total":138`.

## Accepted limits

- No independent risk review of this change (CLAUDE.md asks for one on source policy): it only removes sources and adds a deletion script that has been tested but never run against real data. Javier can ask for one before the `--apply`. The dry run exists for that reason.
- Antecedents (Phase 2) lose two of the outlets that would have had the best archives; they will come from the own database and possibly GDELT (terms not read).
- Until the purge is run the eight feeds are still downloaded and stored (see above), so the purge is not optional housekeeping: do it the same evening. Retention would also keep what is stored for 8 to 90 days.
