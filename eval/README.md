# Clustering evaluation set

1. Run ingestion against real feeds, then `python backend/scripts/export_candidates.py 100`.
2. Open `eval/candidates.csv` and fill in `story_label` (same number = same story; leave blank what is not useful). At least 60 labelled articles are needed.
3. Save the result as `eval/clustering_labeled.csv`.
4. Run `pytest -m eval` (uses the real multilingual model; needs access to Hugging Face).

The third-party headlines and extracts in these CSVs are evaluation data: **do not publish them in the repository** (the labelled CSV is in `.gitignore`).

## What this sample can and cannot say (Task 27)

The file is blind (no story ids, sorted by title) but the selection is not: it takes the newest multi-outlet stories the clustering already grouped, plus the nearest other story to each, and fills the rest with the newest articles. With 100 rows that is a couple of dozen events, chosen by the system's own groups. The pairwise F1 you get is an estimate of how well the grouped events are separated, not of how many events the system misses. Titles that start with `=`, `+`, `-` or `@` are exported with a leading apostrophe so a spreadsheet does not run them; the test reader removes it.
