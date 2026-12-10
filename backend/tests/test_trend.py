from datetime import UTC, datetime, timedelta

from now.trend import ArticleRow, StoryStats, build_stats, independent_source_count, trend_score

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def row(i: int, source: str, agency: str | None = None, key: str | None = None) -> ArticleRow:
    return ArticleRow(i, source, f"title {i}", "extract", NOW - timedelta(hours=1), agency, key)


def test_twenty_outlets_same_wire_count_as_one_source() -> None:
    assert (
        independent_source_count([row(i, f"outlet-{i}", agency="Reuters") for i in range(20)]) == 1
    )


def test_twenty_outlets_same_syndication_key_count_as_one_source() -> None:
    assert independent_source_count([row(i, f"outlet-{i}", key="k1") for i in range(20)]) == 1


def test_distinct_sources_and_repeat_articles() -> None:
    arts = [
        row(1, "a", key="k1"),
        row(2, "a", key="k2"),
        row(3, "b", key="k3"),
        row(4, "c", agency="AFP"),
    ]
    assert independent_source_count(arts) == 3


def test_sections_of_one_outlet_are_one_source() -> None:
    """Task 27: two different articles from BBC World and BBC Health are one newsroom."""
    arts = [
        ArticleRow(1, "bbc-world", "t1", "e", NOW, None, None, "bbc-world"),
        ArticleRow(2, "bbc-health", "t2", "e", NOW, None, None, "bbc-world"),
        ArticleRow(3, "other", "t3", "e", NOW, None, None, None),
    ]
    assert independent_source_count(arts) == 2
    # without the outlet key the same articles read as three
    plain = [
        ArticleRow(a.id, a.source_id, a.title, a.extract, a.published_at, None, None) for a in arts
    ]
    assert independent_source_count(plain) == 3


def stats(n: int, age_h: float) -> StoryStats:
    last = NOW - timedelta(hours=age_h)
    return StoryStats(
        independent_sources=n,
        first_published_at=last - timedelta(hours=2),
        last_published_at=last,
        quality=0.9,
    )


def test_trend_score_grows_with_independent_sources_and_decays_with_age() -> None:
    assert trend_score(stats(6, 1), NOW) > trend_score(stats(2, 1), NOW)
    assert trend_score(stats(4, 1), NOW) > trend_score(stats(4, 24), NOW)
    assert trend_score(stats(0, 1), NOW) == 0.0


def test_build_stats_uses_quality_map_and_time_bounds() -> None:
    arts = [row(1, "a"), row(2, "b")]
    s = build_stats(arts, {"a": 1.0, "b": 0.5})
    assert s.independent_sources == 2
    assert s.quality == 0.75
