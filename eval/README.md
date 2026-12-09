# Clustering evaluation set

1. Run ingestion against real feeds, then `python backend/scripts/export_candidates.py 100`.
2. Open `eval/candidates.csv` and fill in `story_label` (same number = same story; leave blank what is not useful). At least 60 labelled articles are needed.
3. Save the result as `eval/clustering_labeled.csv`.
4. Run `pytest -m eval` (uses the real multilingual model; needs access to Hugging Face).

The third-party headlines and extracts in these CSVs are evaluation data: **do not publish them in the repository** (the labelled CSV is in `.gitignore`).
