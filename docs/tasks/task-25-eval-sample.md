# Task 25: a better sample for the clustering evaluation

> Javier (2026-12-10), about the Task 6 labelling: "No entiendo." (what it is and why it matters). Then: "trabajemos en los tres puntos. Explica como debo participar."

`backend/scripts/export_candidates.py` used to write the 100 newest articles. Most are alone, so a person labelling them finds few pairs about the same event and the evaluation (pairwise F1, 0.80 to pass) measures nothing. `now/evalset.py` builds a sample from the last 72 hours: stories with two or more outlets (up to four articles each), the nearest other story to each of those (a near miss: where the threshold of 0.78 decides whether two stories are one), and the newest articles for what is left. The file stays blind: it does not say which story the system gave each article.

Javier's part is unchanged: label at least 60 rows (`story_label`, same number = same event, blank = not useful), save as `eval/clustering_labeled.csv` (git-ignored: third-party headlines). Then `pytest -m eval`, which needs the real model and the file; I run it and tune the threshold.

Tests: `tests/test_evalset.py` (four, three mutants caught: no near miss, one-outlet stories counted as grouped, the farthest story instead of the nearest).
