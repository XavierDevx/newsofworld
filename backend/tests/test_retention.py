from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from now import retention
from now.ingest import FeedItem, ensure_source, store_items
from now.models import Article, DeletedUrl, RawItem, Story, StorySummary
from now.retention import DEFAULT_RULES, days_to_keep, parse_rules, prune
from now.urls import url_hash
from tests.helpers import make_source

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def story(session: Session, name: str, outlets: int, age_days: float, articles: int = 1) -> int:
    """A story whose newest article is `age_days` old, written by `outlets` different outlets."""
    for k in range(outlets):
        ensure_source(session, make_source(f"src-{k}", f"https://s{k}.example/rss.xml"))
    st = Story(
        article_count=articles,
        last_published_at=NOW - timedelta(days=age_days),
        first_published_at=NOW - timedelta(days=age_days),
    )
    session.add(st)
    session.flush()
    for n in range(max(articles, outlets)):
        session.add(
            Article(
                source_id=f"src-{n % outlets}",
                canonical_url=f"https://a.example/{name}/{n}",
                title=f"{name} {n}",
                extract="",
                published_at=NOW - timedelta(days=age_days),
                story_id=st.id,
            )
        )
    session.commit()
    return st.id


def alive(session: Session, story_id: int) -> bool:
    return session.get(Story, story_id) is not None


def run(session: Session, *, delete_rows: bool = True) -> object:
    return prune(session, NOW, DEFAULT_RULES, delete_rows=delete_rows)


def test_the_default_rules_keep_a_story_longer_the_more_outlets_wrote_it() -> None:
    assert [days_to_keep(n, DEFAULT_RULES) for n in (1, 2, 3, 10)] == [8, 30, 90, 90]


@pytest.mark.parametrize(
    ("outlets", "age", "kept"),
    [
        (1, 7, True),
        (1, 8, True),
        (2, 30, True),
        (3, 90, True),
        (1, 9, False),
        (2, 29, True),
        (2, 31, False),
        (3, 89, True),
        (3, 91, False),
        (6, 89, True),
    ],
)
def test_a_story_goes_when_it_is_older_than_its_keep_time(
    session: Session, outlets: int, age: float, kept: bool
) -> None:
    sid = story(session, "s", outlets, age)
    run(session)
    assert alive(session, sid) is kept


def test_outlets_count_not_articles(session: Session) -> None:
    """Five articles from one outlet are still one outlet: kept 8 days, not 90."""
    sid = story(session, "wire", outlets=1, age_days=20, articles=5)
    run(session)
    assert not alive(session, sid)


def test_deleting_a_story_takes_its_articles_and_summaries_and_nothing_else(
    session: Session,
) -> None:
    old = story(session, "old", 1, 20, articles=2)
    fresh = story(session, "fresh", 1, 1)
    session.add(StorySummary(story_id=old, content_hash="h", summary_json={}))
    session.add(StorySummary(story_id=fresh, content_hash="h", summary_json={}))
    session.commit()
    result = run(session)
    assert (result.stories, result.articles) == (1, 2)  # type: ignore[attr-defined]
    assert session.scalar(select(func.count()).select_from(Article)) == 1
    assert session.scalars(select(StorySummary.story_id)).all() == [fresh]
    assert alive(session, fresh)


def test_a_report_run_counts_and_deletes_nothing(session: Session) -> None:
    sid = story(session, "old", 1, 20, articles=2)
    result = run(session, delete_rows=False)
    assert (result.stories, result.articles) == (1, 2)  # type: ignore[attr-defined]
    assert alive(session, sid) and session.scalar(select(func.count()).select_from(Article)) == 2


def test_articles_that_never_joined_a_story_go_with_the_shortest_keep_time(
    session: Session,
) -> None:
    ensure_source(session, make_source())
    for name, age in (("old", 9), ("new", 2)):
        session.add(
            Article(
                source_id="src-a",
                canonical_url=f"https://a.example/{name}",
                title=name,
                extract="",
                published_at=NOW - timedelta(days=age),
            )
        )
    session.commit()
    run(session)
    assert session.scalars(select(Article.title)).all() == ["new"]


def test_the_raw_layer_goes_with_the_shortest_keep_time(session: Session) -> None:
    ensure_source(session, make_source())
    for guid, age in (("old", 9), ("new", 2)):
        session.add(
            RawItem(source_id="src-a", guid=guid, payload={}, fetched_at=NOW - timedelta(days=age))
        )
    session.commit()
    run(session)
    assert session.scalars(select(RawItem.guid)).all() == ["new"]


def test_a_batch_limit_spreads_a_backlog_over_cycles(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("now.retention.PRUNE_BATCH", 2)
    ids = [story(session, f"s{k}", 1, 20 + k) for k in range(5)]
    run(session)
    assert sum(alive(session, i) for i in ids) == 3  # two per cycle, the oldest first
    assert not alive(session, ids[4]) and not alive(session, ids[3])
    run(session)
    run(session)
    assert not any(alive(session, i) for i in ids)


def test_a_story_with_no_articles_left_is_handled_as_one_outlet(session: Session) -> None:
    st = Story(article_count=0, last_published_at=NOW - timedelta(days=20))
    session.add(st)
    session.commit()
    sid = st.id
    run(session)
    assert session.get(Story, sid) is None


# ---------------------------------------------------------------- the setting


def test_the_rules_are_parsed_and_checked() -> None:
    assert parse_rules("1:8,2:30,3:90") == ((1, 8), (2, 30), (3, 90))
    assert parse_rules("1:10") == ((1, 10),)
    for bad in ("", "x", "2:30", "1:8,1:30", "1:8,2:7", "1:7", "1:8,3:30,2:60"):
        with pytest.raises(ValueError):
            parse_rules(bad)


def test_the_shortest_keep_time_cannot_be_below_the_age_ingestion_drops() -> None:
    """Otherwise an article deleted at 6 days would be fetched again while its feed still lists it."""
    from now.ingest import MAX_ITEM_AGE_DAYS

    with pytest.raises(ValueError):
        parse_rules(f"1:{MAX_ITEM_AGE_DAYS - 1}")


def test_settings_read_the_rules_and_the_mode() -> None:
    from now.config import Settings

    base = Settings.from_env({})
    assert base.retention_rules == DEFAULT_RULES and base.prune_mode == "report"
    got = Settings.from_env({"NOW_RETENTION": "1:10,2:40", "NOW_PRUNE": "DELETE"})
    assert got.retention_rules == ((1, 10), (2, 40)) and got.prune_mode == "delete"
    for env in ({"NOW_PRUNE": "yes"}, {"NOW_RETENTION": "1:3"}):
        with pytest.raises(ValueError):
            Settings.from_env(env)


# ------------------------------------------------ Task 27: findings of the independent review


def test_kept_stories_do_not_starve_the_ones_that_must_go(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OPUS-1: the old query took the oldest candidates and filtered by outlets afterwards, so once
    enough 30- and 90-day stories had piled up (they are always the oldest) no 1-outlet story was
    ever reached and everything was kept 90 days."""
    monkeypatch.setattr("now.retention.PRUNE_BATCH", 2)
    kept = [story(session, f"wide{k}", 3, 20 + k) for k in range(10)]
    lone = story(session, "lone", 1, 10)
    run(session)
    assert not alive(session, lone)
    assert all(alive(session, k) for k in kept)


def test_sections_of_one_outlet_are_one_outlet(session: Session) -> None:
    """OPUS-4: El Pais science and El Pais health are not two outlets for the keep time."""
    for sid, outlet in (("a", None), ("a-sci", "a"), ("b", None)):
        ensure_source(session, make_source(sid, f"https://{sid}.example/rss.xml", outlet=outlet))
    session.commit()

    def two_source_story(name: str, first: str, second: str) -> int:
        st = Story(article_count=2, last_published_at=NOW - timedelta(days=12))
        session.add(st)
        session.flush()
        for n, src in enumerate((first, second)):
            session.add(
                Article(
                    source_id=src,
                    canonical_url=f"https://x.example/{name}/{n}",
                    title=name,
                    extract="",
                    published_at=NOW - timedelta(days=12),
                    story_id=st.id,
                )
            )
        session.commit()
        return st.id

    one_outlet = two_source_story("sections", "a", "a-sci")
    two_outlets = two_source_story("two", "a", "b")
    run(session)
    assert not alive(session, one_outlet)  # one outlet, 12 days > 8
    assert alive(session, two_outlets)  # two outlets, 12 days < 30


def test_a_deleted_article_leaves_a_tombstone_and_the_feed_cannot_bring_it_back(
    session: Session,
) -> None:
    """OPUS-2: an undated item takes the fetch time as its date, so without a tombstone it came
    back as today's news every time retention deleted it."""
    src = make_source()
    undated = FeedItem(
        guid="g",
        url="https://a.example/evergreen",
        title="Evergreen",
        published_at=None,
        summary="",
    )
    assert store_items(session, src, [undated], now=NOW - timedelta(days=9)) == 1
    st = Story(article_count=1, last_published_at=NOW - timedelta(days=9))
    session.add(st)
    session.flush()
    session.execute(Article.__table__.update().values(story_id=st.id))
    session.commit()
    run(session)
    assert session.scalar(select(func.count()).select_from(Article)) == 0
    assert session.scalar(select(DeletedUrl.url_hash)) == url_hash("https://a.example/evergreen")
    assert store_items(session, src, [undated], now=NOW) == 0  # still listed by the feed: ignored
    assert session.scalar(select(func.count()).select_from(Article)) == 0
    other = FeedItem(
        guid="h", url="https://a.example/fresh", title="Fresh", published_at=NOW, summary=""
    )
    assert store_items(session, src, [undated, other], now=NOW) == 1  # the rest goes through


def test_loose_articles_also_leave_a_tombstone_and_a_report_run_none(session: Session) -> None:
    ensure_source(session, make_source())
    session.add(
        Article(
            source_id="src-a",
            canonical_url="https://a.example/loose",
            title="loose",
            extract="",
            published_at=NOW - timedelta(days=9),
        )
    )
    session.commit()
    run(session, delete_rows=False)
    assert session.scalar(select(func.count()).select_from(DeletedUrl)) == 0
    run(session)
    assert session.scalar(select(DeletedUrl.url_hash)) == url_hash("https://a.example/loose")


def test_tombstones_are_forgotten_after_thirty_days(session: Session) -> None:
    session.add(DeletedUrl(url_hash=b"old", deleted_at=NOW - timedelta(days=31)))
    session.add(DeletedUrl(url_hash=b"new", deleted_at=NOW - timedelta(days=29)))
    session.commit()
    run(session)
    assert session.scalars(select(DeletedUrl.url_hash)).all() == [b"new"]


def test_loose_articles_wait_when_clustering_did_not_finish(session: Session) -> None:
    """OPUS-3: after a failed embed or a clustering backlog they are waiting, not abandoned."""
    ensure_source(session, make_source())
    session.add(
        Article(
            source_id="src-a",
            canonical_url="https://a.example/waiting",
            title="waiting",
            extract="",
            published_at=NOW - timedelta(days=9),
        )
    )
    session.commit()
    result = prune(session, NOW, DEFAULT_RULES, delete_rows=True, delete_loose=False)
    assert result.articles == 0
    assert session.scalar(select(func.count()).select_from(Article)) == 1
    assert session.scalar(select(func.count()).select_from(DeletedUrl)) == 0


def test_the_api_cache_setting_is_read_and_checked() -> None:
    from now.config import Settings

    assert Settings.from_env({}).api_cache_s == 3600.0
    assert Settings.from_env({"NOW_API_CACHE_S": "0"}).api_cache_s == 0.0
    assert Settings.from_env({"NOW_API_CACHE_S": "45.5"}).api_cache_s == 45.5
    for bad in ("-1", "nan", "inf", "soon"):
        with pytest.raises(ValueError):
            Settings.from_env({"NOW_API_CACHE_S": bad})


def test_the_report_gives_the_real_totals_behind_the_batch(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(retention, "PRUNE_BATCH", 2)
    for k in range(7):
        story(session, f"s{k}", 1, 20 + k, articles=2)
    result = prune(session, NOW, DEFAULT_RULES, delete_rows=False)
    assert (result.stories, result.articles) == (2, 4)
    assert (result.expired_stories, result.expired_articles) == (7, 14)


def test_a_story_with_a_recent_article_is_kept_whatever_its_stored_date(session: Session) -> None:
    sid = story(session, "s", 1, 40)
    session.add(
        Article(
            source_id="src-0",
            canonical_url="https://a.example/fresh",
            title="fresh",
            extract="",
            published_at=NOW - timedelta(hours=1),
            story_id=sid,
        )
    )
    session.commit()
    run(session)
    assert alive(session, sid)


def test_a_story_that_got_news_after_it_was_chosen_is_not_deleted(
    session: Session, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid = story(session, "s", 1, 9)
    real, chosen = retention._expired_stories, []

    def another_writer(*args: Any, **kwargs: Any) -> list[int]:
        ids = real(*args, **kwargs)
        if not chosen:
            chosen.append(1)
            with Session(engine) as other:
                other.execute(update(Story).where(Story.id == sid).values(last_published_at=NOW))
                other.commit()
        return ids

    monkeypatch.setattr(retention, "_expired_stories", another_writer)
    run(session)
    session.expire_all()
    assert alive(session, sid)


def test_no_chunk_is_deleted_without_the_lock(session: Session) -> None:
    sid = story(session, "s", 1, 9)
    prune(session, NOW, DEFAULT_RULES, delete_rows=True, still_locked=lambda: False)
    assert alive(session, sid) and session.scalar(select(func.count()).select_from(Article)) == 1


def test_stories_wait_when_clustering_did_not_finish(session: Session) -> None:
    sid = story(session, "s", 1, 9)
    prune(session, NOW, DEFAULT_RULES, delete_rows=True, delete_loose=False)
    assert alive(session, sid)
