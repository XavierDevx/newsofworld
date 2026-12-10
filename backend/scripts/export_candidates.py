"""Export articles to eval/candidates.csv for hand labeling.

Usage: python scripts/export_candidates.py [N=100]
The sample holds articles the clustering grouped and the nearest other story to each, plus the
newest articles (see now/evalset.py). Fill the `story_label` column (same integer = same event;
leave blank what is not useful) and save the file as eval/clustering_labeled.csv.
"""

import csv
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from now.db import get_engine
from now.evalset import csv_safe, select_candidates

OUT = Path(__file__).resolve().parents[2] / "eval" / "candidates.csv"


def main(n: int) -> None:
    with Session(get_engine()) as s:
        rows = select_candidates(s, n, datetime.now(UTC))
        OUT.parent.mkdir(exist_ok=True)
        with OUT.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["source_id", "published_at", "title", "extract", "story_label"])
            for a in sorted(rows, key=lambda a: a.title.lower()):
                w.writerow(
                    [
                        a.source_id,
                        a.published_at.isoformat(),
                        csv_safe(a.title),
                        csv_safe(a.extract),
                        "",
                    ]
                )
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
