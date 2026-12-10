import csv
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from now.cluster import assign_pending, embed_pending, pairwise_f1
from now.evalset import csv_plain
from now.ingest import ensure_source
from now.models import Article
from tests.helpers import make_source

LABELED = Path(__file__).resolve().parents[2] / "eval" / "clustering_labeled.csv"
MIN_F1 = 0.80


@pytest.mark.eval
def test_cluster_eval_pairwise_f1_at_least_0_80(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not LABELED.exists():
        pytest.skip(
            "eval/clustering_labeled.csv not found: Javier must label eval/candidates.csv first"
        )
    monkeypatch.setenv("NOW_EMBEDDER", "minilm")
    ensure_source(session, make_source())
    gold: dict[int, int] = {}
    ids: dict[int, int] = {}
    with LABELED.open(encoding="utf-8") as f:
        for n, row in enumerate(csv.DictReader(f)):
            if not row["story_label"].strip():
                continue
            art = Article(
                source_id="src-a",
                canonical_url=f"https://eval.example/{n}",
                title=csv_plain(row["title"]),
                extract=csv_plain(row["extract"]),
                published_at=datetime.fromisoformat(row["published_at"]),
            )
            session.add(art)
            session.flush()
            ids[art.id] = n
            gold[art.id] = int(row["story_label"])
    session.commit()
    assert len(gold) >= 60, "need at least 60 labeled articles"
    embed_pending(session)
    assign_pending(session)
    pred = {a.id: a.story_id for a in session.query(Article).all() if a.story_id is not None}
    assert pairwise_f1(pred, gold) >= MIN_F1
