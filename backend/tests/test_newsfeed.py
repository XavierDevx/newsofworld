import json
import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from typing import Any, get_args

import httpx
import pytest
import yaml

from now.ingest import FeedItem
from now.newsfeed import (
    Item,
    ReadBackError,
    build_items,
    latest,
    main,
    merge,
    read_previous,
    write_files,
)
from now.registry import Category, SourceEntry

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


ENTRY = source(news_use="extract")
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


def test_a_date_in_the_future_waits_until_it_arrives() -> None:
    ahead = [feed_item(published_at=NOW + timedelta(days=30))]
    # listed as new on each run it was still in the feed, it would never leave
    for later in (NOW, NOW + timedelta(days=8), NOW + timedelta(days=16)):
        assert build_items(ENTRY, ahead, later) == []
    [one] = build_items(ENTRY, ahead, NOW + timedelta(days=30, hours=1))
    assert one.published == NOW + timedelta(days=30)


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
    assert status.pop("categories") == list(get_args(Category))
    assert status == {"at": "2027-01-10T12:00:00Z", "feeds": len(REG), "failed": ["busy"]}
    first = json.loads((tmp_path / "sources.json").read_text())[0]
    assert first["site"] == "https://a.example" and first["provenance"] == "test"


FEED = """<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
<item><title>SECRET TITLE</title><link>https://{host}/1</link>
<pubDate>{date}</pubDate><description>SECRET EXTRACT</description></item></channel></rss>"""


def web(failing: set[str] = frozenset(), published: dict[str, Any] | None = None) -> httpx.Client:
    """The feeds a, b, c and, at site.example, whatever was published before."""

    def handle(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "site.example":
            name = request.url.path.removeprefix("/news/")
            if published is None:  # a static host answering a missing file with the app itself
                return httpx.Response(200, html="<!doctype html><title>NOW</title>")
            return httpx.Response(200, json=published.get(name, []))
        if host.split(".")[0] in failing:
            return httpx.Response(500)
        date = format_datetime(datetime.now(UTC) - timedelta(hours=1))
        return httpx.Response(200, text=FEED.format(host=host, date=date))

    return httpx.Client(transport=httpx.MockTransport(handle))


def registry(tmp_path: Path) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(yaml.safe_dump({"sources": [source(i).model_dump() for i in "abc"]}))
    return path


def run(tmp_path: Path, client: httpx.Client, *how: str) -> int:
    how = how or ("--first-run",)
    argv = [str(tmp_path / "out"), "--registry", str(registry(tmp_path)), *how]
    return main(argv, client=client)


def urls(tmp_path: Path) -> set[str]:
    rows = json.loads((tmp_path / "out" / "news" / "chile.json").read_text())
    return {row["url"] for row in rows}


def test_what_was_published_is_kept(tmp_path: Path) -> None:
    before = item("https://a.example/before", datetime.now(UTC) - timedelta(days=2))
    published = {"status.json": {"at": "x"}, "chile.json": [before.model_dump(mode="json")]}
    client = web(published=published)
    assert run(tmp_path, client, "--previous", "https://site.example/") == 0
    assert "https://a.example/before" in urls(tmp_path)


def test_read_back_refuses_the_app_page() -> None:
    with pytest.raises(ReadBackError):
        read_previous("https://site.example", web(published=None))


def test_nothing_is_written_when_the_read_back_fails(tmp_path: Path) -> None:
    assert run(tmp_path, web(), "--previous", "https://site.example") == 1
    assert not (tmp_path / "out").exists()


def test_nothing_is_written_when_most_feeds_fail(tmp_path: Path) -> None:
    assert run(tmp_path, web(failing={"a", "b"})) == 1
    assert not (tmp_path / "out").exists()


def test_one_failing_feed_is_listed_in_status(tmp_path: Path) -> None:
    assert run(tmp_path, web(failing={"b"})) == 0
    status = json.loads((tmp_path / "out" / "news" / "status.json").read_text())
    assert status["failed"] == ["b"]
    assert urls(tmp_path) == {"https://a.example/1", "https://c.example/1"}


def test_the_output_names_no_title(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    assert run(tmp_path, web(failing={"b"})) == 0
    said = capsys.readouterr()
    assert "SECRET" not in said.out + said.err + caplog.text
    assert "b" in said.out


def test_tags_written_as_text_do_not_reach_the_page() -> None:
    [one] = build_items(ENTRY, [feed_item(summary="&lt;p&gt;Hola&lt;/p&gt;")], NOW)
    assert one.extract == "Hola"


def test_a_url_left_by_a_source_that_is_gone_can_be_listed_by_another() -> None:
    [one] = merge([item(source="gone")], [item()], REG, NOW)
    assert one.source == "a"


def test_a_category_that_was_not_published_yet_is_empty_not_a_failure(tmp_path: Path) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        name = request.url.path.removeprefix("/news/")
        if name == "status.json":
            return httpx.Response(200, json={"categories": ["chile"]})
        if name == "chile.json":
            return httpx.Response(200, json=[item().model_dump(mode="json")])
        return httpx.Response(200, html="<!doctype html>")

    client = httpx.Client(transport=httpx.MockTransport(handle))
    assert [i.url for i in read_previous("https://site.example", client)] == [item().url]


def test_a_feed_that_never_answers_does_not_stop_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("now.newsfeed.HARD_FETCH_S", 0.5)
    release = threading.Event()
    date = format_datetime(datetime.now(UTC) - timedelta(hours=1))

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.host == "b.example":
            release.wait(20)
        return httpx.Response(200, text=FEED.format(host=request.url.host, date=date))

    started = time.monotonic()
    assert run(tmp_path, httpx.Client(transport=httpx.MockTransport(handle))) == 0
    release.set()
    assert time.monotonic() - started < 10
    status = json.loads((tmp_path / "out" / "news" / "status.json").read_text())
    assert status["failed"] == ["b"]


def test_the_log_says_which_feeds_gave_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, text="<rss version='2.0'><channel><title>x</title></channel></rss>"
        )

    run(tmp_path, httpx.Client(transport=httpx.MockTransport(handle)))
    assert "no items: a" in capsys.readouterr().out
