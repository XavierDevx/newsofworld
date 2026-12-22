from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from now.db import CYCLE_LOCK_KEY
from now.ingest import ensure_source
from now.models import Article, RawItem, Source, Story, StorySummary
from now.purge import CycleRunning, purge_between_cycles, purge_sources
from tests.helpers import make_source

T0 = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def seed(session: Session) -> dict[str, int]:
    for sid in ("keep", "gone-a", "gone-b"):
        ensure_source(session, make_source(sid, f"https://{sid}.example/rss.xml"))
    mixed = Story(article_count=3, first_published_at=T0, last_published_at=T0 + timedelta(hours=2))
    only_gone = Story(article_count=1, first_published_at=T0, last_published_at=T0)
    only_keep = Story(article_count=1, first_published_at=T0, last_published_at=T0)
    session.add_all([mixed, only_gone, only_keep])
    session.flush()
    rows = {
        "m-gone": ("gone-a", mixed, 0),  # the earliest: the story's primary article
        "m-keep1": ("keep", mixed, 1),
        "m-keep2": ("keep", mixed, 2),
        "g": ("gone-b", only_gone, 0),
        "k": ("keep", only_keep, 0),
    }
    ids: dict[str, int] = {}
    for name, (sid, st, hours) in rows.items():
        a = Article(
            source_id=sid,
            canonical_url=f"https://x.example/{name}",
            title=name,
            extract="",
            published_at=T0 + timedelta(hours=hours),
            story_id=st.id,
        )
        session.add(a)
        session.flush()
        ids[name] = a.id
    mixed.primary_article_id = ids["m-gone"]
    for st in (mixed, only_gone, only_keep):
        session.add(StorySummary(story_id=st.id, content_hash="h", summary_json={"claims": []}))
    session.add(RawItem(source_id="gone-a", guid="1", payload={}))
    session.add(RawItem(source_id="keep", guid="2", payload={}))
    session.commit()
    ids |= {"mixed": mixed.id, "only_gone": only_gone.id, "only_keep": only_keep.id}
    return ids


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_a_dry_run_counts_and_changes_nothing(session: Session) -> None:
    seed(session)
    r = purge_sources(session, ["gone-a", "gone-b"], apply=False)
    assert (r.articles, r.raw_items, r.sources) == (2, 1, 2)
    assert (r.stories_changed, r.stories_deleted) == (1, 1)
    assert count(session, Article) == 5 and count(session, Story) == 3
    assert count(session, StorySummary) == 3


def test_apply_removes_the_sources_and_repairs_the_stories_they_shared(session: Session) -> None:
    ids = seed(session)
    purge_sources(session, ["gone-a", "gone-b"], apply=True)
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Source).where(Source.id == "keep")) == 1
    assert count(session, Source) == 1
    assert {a.title for a in session.scalars(select(Article))} == {"m-keep1", "m-keep2", "k"}
    assert count(session, RawItem) == 1
    mixed = session.get(Story, ids["mixed"])
    assert mixed is not None
    assert mixed.article_count == 2
    assert mixed.first_published_at == T0 + timedelta(hours=1)
    assert mixed.last_published_at == T0 + timedelta(hours=2)
    assert mixed.primary_article_id == ids["m-keep1"]
    assert session.get(Story, ids["only_gone"]) is None
    # the cached summary of a story that changed may quote what was removed: it is dropped
    assert session.get(StorySummary, ids["mixed"]) is None
    assert session.get(StorySummary, ids["only_keep"]) is not None


def test_nothing_to_purge_is_a_no_op(session: Session) -> None:
    seed(session)
    r = purge_sources(session, [], apply=True)
    assert r.articles == 0 and count(session, Article) == 5
    r = purge_sources(session, ["no-such-source"], apply=True)
    assert r.articles == 0 and count(session, Article) == 5


def test_the_dry_run_says_what_retention_would_then_delete(session: Session) -> None:
    for sid in ("a", "b", "c"):
        ensure_source(session, make_source(sid, f"https://{sid}.example/rss.xml"))
    old = T0 - timedelta(days=20)  # three outlets keep it 90 days, one only 8
    st = Story(article_count=3, first_published_at=old, last_published_at=old)
    session.add(st)
    session.flush()
    for sid in ("a", "b", "c"):
        session.add(
            Article(
                source_id=sid,
                canonical_url=f"https://x.example/{sid}",
                title=sid,
                extract="",
                published_at=old,
                story_id=st.id,
            )
        )
    session.commit()
    assert purge_sources(session, ["b", "c"], apply=False, now=T0).stories_newly_expired == 1
    assert purge_sources(session, ["c"], apply=False, now=T0).stories_newly_expired == 0


def test_an_unknown_id_is_named(session: Session) -> None:
    seed(session)
    r = purge_sources(session, ["keep-typo", "gone-a"], apply=False)
    assert r.unknown == ["keep-typo"]


def test_a_purge_does_not_run_while_a_cycle_does(session: Session, engine: Engine) -> None:
    seed(session)
    with engine.connect() as worker:
        worker.execute(text("SELECT pg_advisory_lock(:k)"), {"k": CYCLE_LOCK_KEY})
        with pytest.raises(CycleRunning):
            purge_between_cycles(engine, ["gone-a"])
        worker.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CYCLE_LOCK_KEY})
    assert count(session, Article) == 5
    assert purge_between_cycles(engine, ["gone-a"]).articles == 1
    with engine.connect() as worker:  # the lock was given back
        assert worker.execute(
            text("SELECT pg_try_advisory_lock(:k)"), {"k": CYCLE_LOCK_KEY}
        ).scalar()
        worker.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CYCLE_LOCK_KEY})
