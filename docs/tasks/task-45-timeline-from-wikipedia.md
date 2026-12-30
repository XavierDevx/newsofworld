# Task 45: timeline under a story from Wikipedia, with related news

State: **built, not yet run** (2026-12-30; plan `docs/superpowers/plans/2026-12-30-timeline-drafts.md`). This is a record of the request, the
measurements and the one decision taken before the design (`docs/superpowers/specs/2026-12-30-now-timeline-drafts-design.md`).

## Request (Javier, literal)

> "ahora el próximo foco es encontrar una forma de generar automáticamente bajo una noticia su línea de
> tiempo mediante wikipedia y capturar noticias relacionadas."

> "Insisto en el punto de la similitud de las noticias, mientras más información captures que sea similar
> es porque el hecho es algo importante. Es como lo mismo que la primera versión con el contexto y las
> fuentes relacionadas."

In short: generate, under a story, its timeline from Wikipedia and collect related stories; use the
number of similar reports as the signal that a fact matters.

## Decision

The timeline is a **draft that Javier reviews before it is published**. Nothing is published
automatically. This matches option A of the context design
(`docs/superpowers/specs/2026-12-29-now-context-design.md`).

## Design (approved 2026-12-30; no plan yet)

Javier chose "El sistema propone" and "Con modelo". The design is
`docs/superpowers/specs/2026-12-30-now-timeline-drafts-design.md`.

## Working idea (not approved as a design)

Similarity between reports picks the affair, Wikipedia brings its past, and the same group brings the
related stories.

## Measurement 1: do covered affairs have their own article?

One run over every feed in the registry, with their extracts read for the grouping (the script forced
`news_use: extract` in memory; 2026-12-29, GitHub Actions, commit `6546670`): 4,098 items, 6 feeds failed, grouped with the v1 clustering (MiniLM, 0.78, 72 h) into 3,559
groups.

| Distinct sources | Groups | Of which mundo / tecnologia / chile |
|---|---|---|
| 2 or more | 185 | 101 / 25 / 21 |
| 3 or more | 62 | 47 / 5 / 4 |
| 5 or more | 15 | 12 / 1 / 0 |

Wikipedia (es and en) was searched for 72 groups (3 or more sources, plus 10 Chilean groups with 2).
Hand labels:

| Result | Groups |
|---|---|
| An article about the affair itself | 13 (8 affairs) |
| Only general context (a person, a country, a company) | 38 |
| Nothing useful | 20 |
| Search failed | 1 |

The affairs: Cuba, Gaza, the Serbian election, Ebola, the Spanish investiture, the Mapocho
contamination, the Argentine passport programme and the Chilean Supercopa (the last two have almost no
past to tell).

- The groups with most sources were the affairs with their own article (Cuba first, 36 sources).
- One affair splits into many groups (Cuba: about 15), so **the unit has to be the affair, not the
  story**; the article can be what joins the groups.
- Text similarity does not tell whether an article is the right one: above 0.70 about 4 in 10 were only
  context, and some right matches scored 0.14.
- The Mapocho crisis showed up in groups of only 2 sources: one threshold for all sections would have
  dropped it.

## Measurement 2: do those articles hold dated, referenced facts?

Script of commit `860e9c2`. "Antecedent" means a dated sentence with a reference, older than the current
event.

| Article | Sentences | Dated | Dated and referenced | Antecedents |
|---|---|---|---|---|
| Cuba, the strike (es / en) | 90 / 208 | 13 / 18 | 10 / 11 | 9 / 7 |
| Cuba, the crisis (es) | 173 | 42 | 20 | 20 |
| Gaza casualties (es / en) | 410 / 334 | 159 / 84 | 97 / 59 | 94 / 59 |
| Ebola (es / en) | 192 / 315 | 95 / 26 | 67 / 18 | 67 / 18 |
| Serbian election (en) | 308 | 27 | 23 | 19 |
| Spanish election (es) | 109 | 46 | 12 | 12 |
| Mapocho contamination (es) | 227 | 100 | 51 | 4 |
| Argentine passport (es) / Supercopa (en) | 51 / 4 | 6 / 3 | 1 / 3 | 0 / 1 |

- Extracting dates is not enough: milestones come mixed with detail, reactions and anecdotes (from
  samples of up to 8 sentences per article; good in Cuba and Serbia, poor in Gaza and Ebola).
- Mapocho: of the antecedents in `context/dossiers/los-bronces-2026.json`, the article has the 2007
  permit and a DGA report that may be the same one; it lacks the 2015 sanction and the 2024 charges.
  **For Chilean cases Wikipedia alone is not enough** (Task 44 found the same).

## Measurement 3: can a small model pick the milestones? (Cuba)

Candidates: 36 dated, referenced sentences older than the strike, from three articles (script of commit
`73a33e5`). Against the antecedents of `context/dossiers/cuba-strike-2026.json`:

| Dossier antecedent | Among the candidates |
|---|---|
| 29 Jan, oil order | Yes |
| 15 May, case against Raúl Castro | Yes (the indictment, dated 20 May) |
| 17 May, Axios drone report | No (no candidate mentions drones) |
| 23 Dec, exercises near Guantánamo | No |
| 25 Dec, warning at the UN | No |

One run of Claude Haiku, which saw only the candidates and not the dossier, chose 6: 3 January, 20 May,
10 June, 19 December, 24 December and 26 December. Four are milestones and two are noise. It **omitted
the 29 January executive order**, which was among the candidates three times. It returned only listed
ids, so it could not invent a fact.

## What this does not show

- One day of news, dominated by Cuba. Feeds keep only the newest entries: 86 % of the items were less
  than two days old.
- Labels and quality judgements are the author's, partly on samples. No reference was opened to check
  that it supports its sentence.
- The date extractor is simple and needs date and reference in one sentence. The search heuristic is
  crude, and Wikipedia refused some requests.
- Measurement 3 is a single run with a model that is not the product's (the Gemini and DeepSeek keys can
  only be read from `main`).
- The temporary jobs and scripts were removed; their Actions logs expire with GitHub's retention.

## Open before a design

- What puts an affair in line for a draft (sources per section; Chile needs a lower bar).
- Where the facts Wikipedia lacks come from (the news in the same group, or by hand).
- Where the choice of milestones runs, and whether it uses a model: the entry-screen job has none today.
- How sentences are reused: Wikipedia text is CC BY-SA (attribution and share-alike), and the dossier
  licence is still undecided.

## Finding: Interferencia's links (fixed)

Its feed puts an `<a href>` element, percent-encoded, where each link goes (10 of 10 entries on
2026-12-30), and the same element as each title. `fetch_feed` now takes the href (same host only) and the
title's text. A risk review by a second agent found no critical problem; its minor findings are fixed.

**Accepted limit, not checked:** the database may hold Interferencia rows with the broken address. A
corrected item would be stored next to such a row, not over it. Neon refused the query (quota exceeded,
resets on 2027-01-01). Check it before the worker is turned on:

```sql
SELECT count(*) FROM articles WHERE source_id = 'interferencia' AND canonical_url LIKE '%\%3C%';
```
