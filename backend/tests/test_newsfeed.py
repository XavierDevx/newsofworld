import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from now.ingest import FeedItem
from now.newsfeed import Item, build_items, latest, merge, write_files
from now.registry import SourceEntry

NOW = datetime(2027, 1, 10, 12, tzinfo=UTC)


def source(id: str = "a", **over: Any) -> SourceEntry:
    return SourceEntry(
        **{
            "id": id,
            "name": id.upper(),
            "country": "CL",
            "language": "es",
            "type": "private",
            "ownership": "Somebody",
            "editorial_line": "General.",
            "quality": "medium",
            "provenance": "test",
            "access_policy": "link_only",
            "feed_url": f"https://{id}.example/rss",
            "category": "chile",
            **over,
        }
    )


ENTRY = source()
REG = [ENTRY, source("busy")] + [source(f"s{n}") for n in range(40)]


def item(
    url: str = "https://a.example/1", published: datetime = NOW, source: str = "a", **over: Any
) -> Item:
    fields = {"title": "A title", "language": "es", "category": "chile", "extract": "Words"}
    return Item(url=url, published=published, source=source, **{**fields, **over})


def feed_item(
    url: str = "https://a.example/1",
    title: str = "A title",
    published_at: datetime | None = NOW,
    summary: str = "Words",
) -> FeedItem:
    return FeedItem(guid=url, url=url, title=title, published_at=published_at, summary=summary)


def test_an_item_older_than_seven_days_leaves() -> None:
    old = item(url="https://a.example/1", published=NOW - timedelta(days=7, seconds=1))
    kept = item(url="https://a.example/2", published=NOW - timedelta(days=6, hours=23))
    assert [i.url for i in merge([old, kept], [], REG, NOW)] == [kept.url]


def test_a_known_url_keeps_its_first_date_and_takes_the_new_title() -> None:
    first = item(published=NOW - timedelta(days=3))
    again = item(published=NOW, title="Corrected")
    [one] = merge([first], [again], REG, NOW)
    assert (one.published, one.title) == (first.published, "Corrected")


def test_an_undated_item_is_not_listed() -> None:
    assert build_items(ENTRY, [feed_item(published_at=None)], NOW) == []


def test_a_future_date_becomes_the_time_it_was_first_seen() -> None:
    [one] = build_items(ENTRY, [feed_item(published_at=NOW + timedelta(days=30))], NOW)
    assert one.published == NOW


def test_hostile_feed_content_is_cleaned() -> None:
    assert build_items(ENTRY, [feed_item(url="javascript:alert(1)")], NOW) == []
    hostile = feed_item(title="<b>Hi</b>", summary="<img src=x onerror=y()>Text")
    [one] = build_items(ENTRY, [hostile], NOW)
    assert (one.title, one.extract) == ("Hi", "Text")


def test_latest_caps_a_busy_source_in_the_first_thirty() -> None:
    busy = [
        item(f"https://busy.example/{n}", NOW - timedelta(minutes=n), "busy") for n in range(50)
    ]
    others = [
        item(f"https://s{n}.example/1", NOW - timedelta(hours=2, minutes=n), f"s{n}")
        for n in range(40)
    ]
    got = latest(merge(busy + others, [], REG, NOW))
    assert sum(i.source == "busy" for i in got[:30]) == 3
    assert len(got) == 90
    assert len(latest([i for i in busy for _ in range(3)])) == 100


def test_news_use_is_applied_to_new_and_published_items() -> None:
    title_only = source(news_use="title")
    [one] = build_items(title_only, [feed_item()], NOW)
    assert one.extract == ""
    assert merge([item()], [], [title_only], NOW)[0].extract == ""
    assert merge([item()], [], [source(news_use="none")], NOW) == []
    assert build_items(source(news_use="none"), [feed_item()], NOW) == []


def test_an_item_of_a_source_that_left_the_registry_is_dropped() -> None:
    assert merge([item(source="gone")], [], REG, NOW) == []


def test_category_files_hold_at_most_200_and_no_category_is_missing(tmp_path: Path) -> None:
    items = [item(f"https://a.example/{n}", NOW - timedelta(minutes=n)) for n in range(250)]
    write_files(tmp_path, items, ["busy"], REG, NOW)
    news = tmp_path / "news"
    assert len(json.loads((news / "chile.json").read_text())) == 200
    assert json.loads((news / "economia.json").read_text()) == []
    assert len(json.loads((news / "latest.json").read_text())) == 100
    status = json.loads((news / "status.json").read_text())
    assert status == {"at": "2027-01-10T12:00:00Z", "feeds": len(REG), "failed": ["busy"]}
    first = json.loads((tmp_path / "sources.json").read_text())[0]
    assert first["site"] == "https://a.example" and first["provenance"] == "test"
