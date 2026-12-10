from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy.orm import Session

from now.evalset import select_candidates
from now.ingest import ensure_source
from now.models import EMBEDDING_DIM, Article, Story
from tests.helpers import make_source

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def vec(axis: int, tilt: float = 0.0) -> np.ndarray:
    v = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    v[axis] = 1.0
    v[(axis + 1) % EMBEDDING_DIM] = tilt
    return v / np.linalg.norm(v)


def story(
    session: Session,
    name: str,
    outlets: int,
    centroid: np.ndarray,
    hours: float,
    articles: int | None = None,
) -> int:
    for k in range(outlets):
        ensure_source(session, make_source(f"src-{k}", f"https://s{k}.example/rss.xml"))
    st = Story(
        article_count=outlets,
        centroid=centroid,
        last_published_at=NOW - timedelta(hours=hours),
    )
    session.add(st)
    session.flush()
    for k in range(articles or outlets):
        session.add(
            Article(
                source_id=f"src-{k % outlets}",
                canonical_url=f"https://a.example/{name}/{k}",
                title=f"{name} {k}",
                extract="",
                published_at=NOW - timedelta(hours=hours),
                story_id=st.id,
            )
        )
    session.commit()
    return st.id


def test_the_sample_holds_grouped_articles_and_the_nearest_other_story(session: Session) -> None:
    """Newer lone stories would fill the sample on their own: the grouped story and its near miss
    have to get in by the rule, not by being new."""
    for k in range(12):
        story(session, f"lone{k}", 1, vec(200 + k), hours=k + 1)
    story(session, "wire", 1, vec(300), hours=20, articles=2)  # one outlet twice: not "grouped"
    story(session, "grouped", 3, vec(0), hours=30)
    story(session, "near-miss", 1, vec(0, tilt=0.4), hours=40)  # closest other story
    story(session, "far", 1, vec(100), hours=45)  # unrelated
    titles = {a.title for a in select_candidates(session, 8, NOW)}
    assert {"grouped 0", "grouped 1", "grouped 2", "near-miss 0"} <= titles
    assert "far 0" not in titles and "wire 0" not in titles


def test_the_sample_is_filled_with_the_newest_articles_up_to_n(session: Session) -> None:
    for k in range(10):
        story(session, f"alone{k}", 1, vec(k), hours=k + 1)
    got = select_candidates(session, 6, NOW)
    assert len(got) == 6
    assert [a.title for a in got] == [f"alone{k} 0" for k in range(6)]  # newest first


def test_articles_older_than_the_window_are_left_out(session: Session) -> None:
    story(session, "old", 1, vec(0), hours=200)
    assert select_candidates(session, 10, NOW) == []


def test_the_sample_never_has_the_same_article_twice(session: Session) -> None:
    story(session, "grouped", 2, vec(0), hours=5)
    got = select_candidates(session, 50, NOW)
    assert len({a.id for a in got}) == len(got) == 2


def test_a_title_that_looks_like_a_formula_is_exported_as_text_and_read_back() -> None:
    """SNT-11: =HYPERLINK(...) in a feed title would run when the CSV is opened in a spreadsheet."""
    from now.evalset import csv_plain, csv_safe

    for bad in ("=1+1", "+cmd", "-2", "@SUM(A1)", "\tx", "\rx"):
        assert csv_safe(bad).startswith("'") and csv_plain(csv_safe(bad)) == bad
    for fine in ("Quake hits the coast", "", "'quoted' title", "It's -1"):
        assert csv_safe(fine) == fine and csv_plain(fine) == fine
