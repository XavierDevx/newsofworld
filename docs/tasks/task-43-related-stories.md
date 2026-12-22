# Task 43: related earlier stories (design only)

Approved by Javier on 2026-12-22, as relayed by the coordinator: "'related earlier stories' from our own database using existing embeddings, no LLM, shown as related and never as causes". Nothing here is implemented. It is a large task by `CLAUDE.md` (public API and more than one module).

This design assumes that `task-36-fixes-backend` and `task-36-wire-count` are merged.

## 1. Recommendation

**Do not build the feature now. Build the test first, in mid-January, and the feature only if it passes.**

- **There is almost no "earlier" yet.** History starts on 2026-12-09, 13 days ago. Thirty days exist on 8 January and ninety on 9 March 2027.
- **Similarity alone will probably not be good enough.** In a first check (section 2) it scored "another earthquake, elsewhere" *higher* than "the next chapter of this story".
- **Cost is not the obstacle.** It fits the free limits easily (section 5).

The test is not wasted if the feature fails. Finding candidates in our own database without AI is step 2 of Phase 2 (Task 26), so its labelled set serves there too.

## 2. First evidence

Both checks ran locally with the production model (`paraphrase-multilingual-MiniLM-L12-v2`). Neither is the evaluation of section 6.

**A. The labelled clustering set** (115 articles, 17 events, 9 to 13 December; private file):

| Pairs | Count | Similarity (5 %, median, 95 %) |
|---|---|---|
| Same event | 1,101 | 0.67, 0.80, 0.89 |
| Different events | 5,454 | -0.07, 0.06, 0.25 |

- Unrelated news is easy to reject: 7 of 5,454 different-event pairs reach 0.60.
- **The same event often scores below the 0.78 used for grouping** (38 % of its pairs). So the range just under 0.78, where related stories would be found, is also full of split pieces of one event.
- The highest-scoring different events were two separate cocaine seizures in the Caribbean, by different countries (0.80). Same kind of news, not one story.

**B. Sixteen headline pairs written for this check**, eight of each kind:

| Pair | Lowest | Median | Highest |
|---|---|---|---|
| Same matter, later chapter ("Senate opens inquiry into the port contract scandal" / "Transport minister resigns over the port contract scandal") | 0.30 | **0.66** | 0.80 |
| Same kind, another event ("Bus crash leaves 12 dead in Peru" / "Bus crash leaves 15 dead in India") | 0.68 | **0.73** | 0.95 |

No threshold separates these two groups. The pairs are few and invented by the author of this document, so they show the risk and do not measure it. Real stories average several articles, which may help.

## 3. What "related" means

| Label | Meaning | Shown? |
|---|---|---|
| **Same matter** | an earlier chapter of the same affair: same people, place, case, conflict or decision | **yes** |
| Same event | a piece of the same event that the grouping split off | no, it is a duplicate |
| Same kind | another event of the same type (another quake, another match) | no (question 1) |
| Unrelated | | no |

## 4. Design, if the test passes

### 4.1 Choosing (SQL inside Neon, no LLM)

For each story whose page is published:

1. **Earlier:** the candidate's last article is more than 72 hours before this story's first one. That is the grouping window: anything closer could be a split piece of the same event.
2. **At least two outlets.** Single-outlet stories go after 8 days anyway.
3. **Not sport** (question 4), and only outlets of the curated registry.
4. **The 8 nearest by similarity** between story centroids, above a minimum set by the test.
5. **A second signal, if the test shows it helps:** the two stories share an uncommon word in their titles, usually a name. It is still not an LLM. It will miss names spelled differently between languages.
6. **At most 3**, without near-copies of each other, newest first. Often none.

**Accepted limit:** a story that is still being covered is never "earlier", even if it began weeks ago.

### 4.2 Data flow

```
Neon: centroids compared inside the database
  -> now/related.py -> GET /stories/{id} gains "related": [...]
  -> publish.py stores the page in D1 as today -> Worker -> story page
```

- **Visitors never reach Neon.** The search runs only when the worker publishes. The Worker does not change.
- **Not to be switched on while Fly still serves the site:** there each story view would run the search on Neon. It stays behind a setting until Task 35 T9.
- **No new table or column.** The results live in the page.

```json
"related": [
  {"title": "…", "url": "https://…", "source": {"id": "…", "name": "…"}, "lang": "es",
   "published_at": "2027-01-04T10:12:00+00:00"}
]
```

- It is an added field on story pages only. The front end treats a missing field as empty.
- Each item is the candidate's primary article and **links to the outlet**. An older story usually has no page in D1, because pages stay for only 7 days after leaving the lists, so a link inside NOW would break.
- **The nested `source.id` is required.** The takedown of Task 36 finds pages by searching for `"id":"<source>"`, so removing an outlet also removes pages that only mention it here.
- The similarity value is not stored. It means nothing to a reader and would cause needless rewrites.

### 4.3 On the page

`DESIGN.md` first. A short list after "Other coverage":

> **Related earlier coverage**
> *Headline of the earlier article*
> La Tercera, 4 January
>
> Found by comparing texts. It does not mean that one event led to the other.

- Never under "How we got here", never on the story's time line, and without words such as "led to", "because", "background" or "context". That place belongs to Phase 2.
- With nothing to show, the block is absent. "Nothing earlier on record" would be misleading while history is this short.

### 4.4 Effect on Task 33 and retention

- **Dropping old article embeddings does not affect this.** It uses the stories' centroids.
- **It does add a condition to Task 33: keep the centroid of every story with two or more outlets.** Dropping it only for old single-outlet stories, as Task 33 proposes, is fine.
- Moving centroids to `halfvec` should work, but the test must be repeated if it happens.
- **Fix first in Task 33:** `embed_pending` would recompute every dropped embedding (retention review, I6).
- Reach is limited by retention: 30 days for two outlets, 90 for three or more.

## 5. Cost

Measured on a local synthetic database (random clustered vectors, 342 stories searched, 8 candidates each, byte-counting proxy). 90,000 stories is about the steady state Task 33 guesses for stories with two or more outlets.

| | 20,000 stories | 90,000 stories |
|---|---|---|
| Search time, local machine | 5.2 s | 22.1 s |
| Read from Postgres: ids and scores | 43 KB | 83 KB |
| Read from Postgres: details of 1,026 results | 273 KB | 274 KB |

| Resource | Estimate | Limit |
|---|---|---|
| Neon transfer | about 0.36 MB per publish: **95 to 125 MB a month** at 9 to 12 publishes a day. Up to about 290 MB if the title check of 4.1 runs outside the database | 5 GB; Task 36 estimates 2.2 to 2.6 GB already in use |
| Neon storage | **0** | 1 GiB |
| Neon compute | about 2 CU-hours a month, if Neon's smallest machine is 4 times slower than this one (*guess*) | 100 |
| D1 storage | about 2 KB more per story (3 items, 2 languages). On Task 36's estimate of 90 to 270 MB, **20 to 60 MB more** | 500 MB |
| D1 writes | no new rows; some pages are rewritten when their list changes | 100,000 a day |
| Cycle time | up to 1 or 2 minutes in a cycle that publishes (*guess*) | the 38-minute deadline |

If the search is too slow on Neon, search only stories that are new or changed. An index (HNSW) is the last resort, because it costs storage.

## 6. Evaluation: the gate

Written before any feature code. The rules below are fixed **before** labelling.

**The set**
- 50 stories from the published lists, at least 30 days after history starts (from 8 January): 35 with two or more outlets from the general lists, 15 from Chile. No sport.
- For each, up to 5 candidates with similarity 0.45 or more, chosen by rule 1 to 3 of section 4.1. That is at most 250 pairs.
- The order is shuffled and the score hidden, so the person labelling is not steered.
- One small read from Neon after 1 January (estimate: under 0.5 MB).
- **Titles and extracts stay out of the repository**, like the clustering set (`.gitignore`). Only the totals are published.

**Labelling:** Javier gives each pair one of the four labels of section 3.

**Method:** 20 stories to choose the minimum similarity and whether the shared word helps; 30 stories, untouched until then, for the result.

| Measure, on the 30 stories | Pass |
|---|---|
| Of the items that would be shown, how many are "same matter" | **85 % or more** |
| Unrelated items shown | at most 1 |
| Stories with at least one item | at least 25 % |
| Items shown in total | at least 40, otherwise the result is "not enough data", not a pass |

With 34 correct of 40 the true figure could still be anywhere from about 71 % to 93 % (95 % interval). It is a check for a portfolio, not proof.

- **Pass:** build steps R3 to R5.
- **Not enough data:** repeat in February with more history.
- **Fail:** do not ship, and do not lower the bar. Record the result and keep the set for Phase 2, where the LLM chooses among these same candidates.

**Afterwards:** the measure is a command (`pytest -m eval`), run again when the model, the threshold or the vector format changes.

## 7. Steps

| # | Step | Size | Depends on |
|---|---|---|---|
| R1 | `now/related.py` (the search, as a pure query with tests) and a script that exports the blind set | M | Neon available, 8 January |
| R2 | Javier labels; the evaluation command; the result written here | S | R1, question 2 |
| | **Stop here unless it passes** | | |
| R3 | `related` in the story page behind a setting; publish and takedown tests; measure bytes and seconds with the bench | M | R2 passed, Task 35 T9 |
| R4 | `DESIGN.md`, then the block on the story page, both languages, with tests | S | R3 |
| R5 | Independent review, merge, compare Neon transfer before and after | S | R4 |

## 8. Risks

| Risk | Handling |
|---|---|
| Readers take "related" for "cause" | fixed sentence, separate place, no causal words. Some will still do so |
| Same kind of event shown as the same matter | the main risk; the gate exists for it |
| Two tragedies or two people side by side with no real link | at most one unrelated item in the test. A wrong pair in a crime story can harm someone. If the test shows such a case, leave crime out |
| The number of stories with something to show changes as history grows | repeat the evaluation in March |
| One person labels | accepted for this project; stated with the result |

## 9. What must not be public

- Labelled titles and extracts, similarity scores and rejected candidates.
- Extracts of the earlier articles: title, outlet, date and link are enough.
- Anything from an outlet that was removed (section 4.2).

## 10. Questions only Javier can answer

1. **Does "another event of the same kind" count as related?** Recommendation: **no**. It is what similarity finds most easily, and it explains nothing about the story.
2. **Will you label up to 250 pairs in mid-January?** I estimate one to two hours. Recommendation: **yes, or drop the feature**. Without it nobody knows whether the block tells the truth.
3. **Is it acceptable that the links go to the outlet and not to a NOW page?** Recommendation: **yes**.
4. **Leave sport out?** Recommendation: **yes**. Every match resembles the last one.

## 11. Not verified

- How many stories with two or more outlets exist today, and how many published stories have a real predecessor. This decides whether 25 % is reachable.
- Search speed on Neon.
- Real page sizes in D1: publishing has not run in production yet.
- Whether the shared-word rule helps. It was not tested.
