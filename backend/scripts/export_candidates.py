"""Export recent articles to eval/candidates.csv for hand labeling.

Usage: python scripts/export_candidates.py [N=100]
Then fill the `story_label` column (same integer = same story) and save the
file as eval/clustering_labeled.csv.
"""

import csv
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from now.db import get_engine
from now.models import Article

OUT = Path(__file__).resolve().parents[2] / "eval" / "candidates.csv"


def main(n: int) -> None:
    with Session(get_engine()) as s:
        rows = s.scalars(select(Article).order_by(Article.published_at.desc()).limit(n)).all()
        OUT.parent.mkdir(exist_ok=True)
        with OUT.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["source_id", "published_at", "title", "extract", "story_label"])
            for a in sorted(rows, key=lambda a: a.title.lower()):
                w.writerow([a.source_id, a.published_at.isoformat(), a.title, a.extract, ""])
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
