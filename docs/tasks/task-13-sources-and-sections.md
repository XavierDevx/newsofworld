# Task 13: Spanish and English sources, and a section filter

## Javier's literal request (2026-12-09)

> "Podrías incorporar fuentes en español e ingles? además de dejar un filtro de visualización por tipo de noticia Chile/Mundo(actual)/Negocios/Tecnología/Salud/Cinema & TV."

His answer to the one open choice (asked 2026-12-09; the recommended alternative was a topic per feed in the registry):

| Question | Answer |
|---|---|
| How a story gets Negocios, Tecnología, Salud or Cine & TV | **Automatic, by embeddings** (zero cost of LLM, no registry change) |

## Why this is a large task

New columns (schema), a public API contract (`section`), a new worker stage, new sources in the registry (source policy) and a new interface element (DESIGN.md).

## Contract with the plan, the spec and the earlier tasks

- The registry today has 17 sources, all English, none Chilean (`sources/sources.yaml`). Every entry needs the full descriptive profile and `provenance`; new entries are "Agent draft ... pending review by Javier" like the existing ones, all `link_only`. No left-right rating.
- A feed that fails is routine (Task 12 exit policy), so an unverified feed does not break the worker; it shows in the report.
- The language of the **summaries** and a language filter of the news are not part of this task (DESIGN.md 9.1, CLAUDE.md "Next").
- The API never embeds and never calls an LLM: the topic is computed by the worker and stored.

## Decisions (mine, to be confirmed by Javier)

1. **Sections** are `world`, `chile`, `business`, `tech`, `health`, `screen` (Cine & TV). `world` is today's behaviour: everything.
2. **Chile** = a story where at least half of the articles come from sources whose `country` is `CL`. Not "any article": a Chilean outlet that also covers a foreign story would otherwise fill the section with world news. Accepted limit: a Chilean story reported mostly by foreign outlets is not in the section.
3. **Topic** of a story = the nearest of a set of short descriptions (English and Spanish) to the story's centroid, among the four topics and a few "everything else" classes (politics and conflict, crime, sport, weather and disasters, society). Winning an "everything else" class, or scoring under a minimum, gives no topic: the story stays in `world` only. A story has at most one topic.
4. Computed by a new worker stage `topics` after `cluster`, for the stories of the last 72 hours, every cycle (idempotent: the centroid moves as articles join).
5. `GET /digest` and `GET /stories` take `section` (a fixed set; anything else is 422). The earlier `section=<country code>` of `/stories` is replaced (the front end never used it).
6. Front end: a row of links under the page title on Digest and Stories, the current one marked, the choice kept in the address (`?s=business`) so it survives reload and the back button. DESIGN.md gets the component.
7. Sources: new Spanish and English entries, Chilean ones included, with feed URLs checked by Javier from his computer before they enter the registry (the build machine cannot reach them); the first worker run checks them from the runner.

## Not verified (accepted limit, written in the ledger)

- **The accuracy of the topic.** Tests use the offline hashing embedder, so they prove the mechanism (which class wins, the minimum, the stored value) and not the quality. The thresholds are untuned guesses. Measuring needs a hand-labelled sample from real stories (like Task 6); until then a story can land in the wrong section or in none.
- **Boundaries between topics** (technology vs business) are blurry by nature.

## What this slice builds

1. Migration `0004`: `stories.topic` (String(16), nullable), `stories.topic_score` (Float, nullable).
2. `backend/now/topics.py`: the descriptions, `classify(centroids)`, `classify_recent(session)`.
3. Worker stage `topics`; report unchanged.
4. API: `section` on `/digest` and `/stories`; `topic` in the story card.
5. Front end: the section row, i18n (English, Spanish), tests (unit and end to end with axe).
6. Registry: new sources after Javier's feed check.
7. DESIGN.md, deployment/architecture notes, ledger.

## Out of scope

Language filter, summaries in Spanish, tuning the thresholds, a labelled sample, per-section digests with their own length.
