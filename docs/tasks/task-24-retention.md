# Task 24: how long stories are kept

> Javier (2026-12-10): "Eliminar artículos poco relevantes, extremadamente localistas." And, asked for a rule: "En el 2 conservar por 8 días las historias que tienen menos fuentes. La idea es premiar la información que tenga mayor acceso por parte de las páginas."

## Why

About 300 to 400 new articles an hour enter (4,016 in the first 11 cycles of 2026-12-10). Each keeps a 384-number vector, usually a story of its own with another vector, and a raw-layer row. Nothing was ever deleted, so the database grows by tens of MB a day (my estimate, not measured: ask Neon). "Extremely local" cannot be detected; the number of outlets that covered a story can, and it is the reward Javier asked for.

## Rule (`now/retention.py`)

A story is kept for a number of days counted from its **newest article**, by how many **different outlets** wrote it:

| outlets | kept |
|---|---|
| 1 | 8 days (Javier's number) |
| 2 | 30 days |
| 3 or more | 90 days |

The 30 and 90 are my choice, not Javier's; they are one setting (`NOW_RETENTION="1:8,2:30,3:90"`). Outlets, not independent origins: three outlets that copied one wire count as three here (a wide spread of pages is what Javier wants to reward), unlike in the trend. The Chile section has **no exception** (Javier gave none).

When a story goes, its articles and summary go with it. Also deleted: articles that never joined a story and are older than the shortest keep time, and the **raw layer** (`raw_items`) older than the shortest keep time (it only repeats the article's metadata).

`parse_rules` rejects a first keep time below `MAX_ITEM_AGE_DAYS` (8): ingestion drops items older than that, so a deleted article with a real date does not come back from a feed that still lists it. **Correction (Task 27):** that protection does not cover items with no date or a date in the future, which take the fetch time as their date; they came back every 8 days. Retention now leaves a tombstone (a hash of the URL, 30 days) for every article it deletes and ingestion skips tombstoned URLs.

## How it runs

A last worker stage, `retention`, skipped once the cycle deadline has passed, at most 2,000 stories per cycle (a backlog is spread over cycles, oldest first). `NOW_PRUNE`:

- `report` (**default**): counts what would be deleted and puts it in the cycle report (`retention`: stories, articles, raw_items). Deletes nothing.
- `delete`: deletes.
- `off`: no stage.

To switch it on: read the `retention` numbers of a few cycles, then set the repository variable `NOW_PRUNE` to `delete` (GitHub: Settings, Secrets and variables, Actions, Variables; the workflow passes it to the worker, an unset variable means `report`). `NOW_RETENTION` works the same way. Deleting cannot be undone (Neon's restore window is the only way back).

## Accepted limits

- It does not look at the story's age by `published_at` of the first article, but by the newest: a story that keeps getting articles stays.
- A story that only two outlets covered 31 days ago is deleted even if it would have been a good antecedent. That is the price of the storage limit; the rule is a setting.
- Outlets are counted from the stories' articles when the story is checked. **Correction (Task 36):** articles removed earlier do lower the count, so purging a source can shorten the time a story is kept. The purge dry run says how many stories retention would then delete (`stories_newly_expired`).
- Independently reviewed 2026-12-10 (Opus, clean context; findings OPUS-1..7, fixed or accepted in `docs/tasks/task-27-review-fixes.md`). Deleting data is the change in this project that most deserves the other person's review before `NOW_PRUNE=delete` is set.

## Tests

`tests/test_retention.py` (rules and boundaries, outlets not articles, what goes with a story, report mode deletes nothing, loose articles, the raw layer, the batch limit, the settings) and four in `test_worker_e2e.py` (default counts, delete, off, skipped when late). Mutants caught: articles counted as outlets, summaries kept, report mode deleting, raw layer kept, loose articles kept, no batch limit, boundary moved. One mutant (the starting value of the keep time) is equivalent and cannot be caught.

## Changes from the retention review (Task 36, `docs/reviews/retention-purge-review.md`)

- The report also gives `expired_stories` and `expired_articles`: everything past its keep time, not only the 2,000 stories of one cycle (I1).
- A story's age is that of its newest article when that is newer than `last_published_at`. Each chunk locks its stories and checks them again before deleting, and stops if the cycle lock is lost (M3).
- When embedding or clustering did not finish, no story is deleted either (M4).
- In `delete` mode nothing is deleted when every feed failed or the newest article is more than a day from the clock; the report says so under `skipped` (M2).
- The log line of the stage names the rules in use (M1). Still valid and still dangerous: `NOW_RETENTION=1:8`; leave the variable unset.
- Not decided: an exception for "context sources" (I3, Javier). Not done: backup and mode in the report (I2), database space (M6).
