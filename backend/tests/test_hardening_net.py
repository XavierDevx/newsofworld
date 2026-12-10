"""Findings F4, F14, F15, F18, N1, N2, N3, N4 of docs/reviews/phase1-risk-review.md."""

import gzip
import time
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from now import ingest
from now.ingest import FeedItem, _extract, fetch_feed, store_items
from now.models import Article, RawItem
from now.opml import parse_opml
from now.reader import ReaderFailed, ReaderRefused, fetch_reader
from now.urls import canonicalize_url
from tests.helpers import feed_bytes, make_source
from tests.test_ingest import count, item

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def client_returning(resp: httpx.Response) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda req: resp))


# ------------------------------------------------------------------ F4: resource exhaustion


def test_fetch_feed_rejects_oversized_and_gzip_bomb_responses() -> None:
    big = httpx.Response(200, content=b"x" * (ingest.MAX_FEED_BYTES + 1))
    res = fetch_feed(make_source(), client_returning(big), None)
    assert res.status == "error" and "too large" in (res.error or "")
    bomb = gzip.compress(b"\0" * (ingest.MAX_FEED_BYTES + 1_000_000))
    zipped = httpx.Response(200, content=bomb, headers={"content-encoding": "gzip"})
    assert fetch_feed(make_source(), client_returning(zipped), None).status == "error"


def test_fetch_feed_has_a_total_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ingest, "FEED_DEADLINE_S", -1.0)
    res = fetch_feed(make_source(), client_returning(httpx.Response(200, content=b"<rss/>")), None)
    assert res.status == "error" and "timeout" in (res.error or "")


def test_feed_with_entity_declarations_is_rejected() -> None:
    xml = (
        b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "aaaaaaaaaa">]>'
        b'<rss version="2.0"><channel><title>T</title><item><title>&a;&a;</title>'
        b"<link>https://a.example/x</link></item></channel></rss>"
    )
    res = fetch_feed(make_source(), client_returning(httpx.Response(200, content=xml)), None)
    assert res.status == "error" and res.items == []


def test_extract_is_linear_on_unclosed_tags() -> None:
    start = time.perf_counter()
    out = _extract("<" * 80_000)
    assert time.perf_counter() - start < 0.5
    assert len(out) <= ingest.EXTRACT_MAX
    assert _extract("<p>Hello <b>big</b> world</p>") == "Hello big world"


# ------------------------------------------------------------------ F18 + N1: stored fields


def test_title_and_guid_are_capped_before_storage(session: Session) -> None:
    long = item(url="https://a.example/long", guid="g" * 5000, title="t" * 5000)
    assert store_items(session, make_source(), [long], now=NOW) == 1
    art = session.scalars(select(Article)).one()
    raw = session.scalars(select(RawItem)).one()
    assert len(art.title) <= ingest.TITLE_MAX
    assert len(raw.guid) <= ingest.GUID_MAX and len(raw.payload["title"]) <= ingest.TITLE_MAX
    assert len(raw.payload["guid"]) <= ingest.GUID_MAX


def test_nul_bytes_are_stripped_and_one_bad_item_does_not_roll_back_the_rest(
    session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """A lone surrogate cannot be encoded for the database: the statement for the whole feed
    fails, so the feed is stored again item by item and only that item is lost."""
    items: list[FeedItem] = [
        item(url="https://a.example/1", guid="g1", title="a\x00b", summary="x\x00y"),
        item(url="https://a.example/2", guid="bad\ud800"),
        item(url="https://a.example/3", guid="g3"),
    ]
    with caplog.at_level("WARNING", logger="now.ingest"):
        assert store_items(session, make_source(), items, now=NOW) == 2
    assert "storing item by item" in caplog.text and "item skipped" in caplog.text
    assert count(session) == 2
    assert session.scalar(select(func.count()).select_from(RawItem)) == 2
    first = session.scalars(select(Article).where(Article.canonical_url.like("%/1"))).one()
    assert first.title == "ab" and first.extract == "xy"


# ------------------------------------------------------------------ F15 + N2: error hygiene


def test_fetch_errors_never_echo_the_url_or_its_query() -> None:
    src = make_source(feed_url="https://a.example/rss?apikey=SECRET123")

    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {req.url}")

    res = fetch_feed(src, httpx.Client(transport=httpx.MockTransport(boom)), None)
    assert res.status == "error" and "SECRET123" not in (res.error or "")
    bad = httpx.Response(200, content=feed_bytes("malformed.xml"))
    res = fetch_feed(src, client_returning(bad), None)
    assert res.status == "error" and "SECRET123" not in (res.error or "")


def test_invalid_location_header_is_an_error_not_an_exception() -> None:
    weird = httpx.Response(302, headers={"location": "javascript:alert(1)"})
    assert fetch_feed(make_source(), client_returning(weird), None).status == "error"
    with pytest.raises((ReaderRefused, ReaderFailed)):
        fetch_reader(
            "https://a.example/n",
            make_source(access_policy="reader_transient"),
            client_returning(weird),
        )


# ------------------------------------------------------------------ N3, N4, F14


@pytest.mark.parametrize("host", ["64:ff9b::7f00:1", "::ffff:0:127.0.0.1", "2002:7f00:1::"])
def test_nat64_siit_and_6to4_literals_are_not_public(host: str) -> None:
    from now.netguard import is_public_host

    assert not is_public_host(host)


@pytest.mark.parametrize("host", ["localhost.", "LOCALHOST.", "foo.localhost."])
def test_opml_prefilter_drops_trailing_dot_localhost(host: str) -> None:
    xml = f'<opml><body><outline type="rss" text="x" xmlUrl="http://{host}/rss"/></body></opml>'
    assert parse_opml(xml.encode()) == []


def test_canonicalize_rejects_non_http_schemes_and_keeps_amp_org() -> None:
    assert canonicalize_url("http://amp.org/a") == "https://amp.org/a"
    assert canonicalize_url("https://amp.example.com/a") == "https://example.com/a"
    for bad in ("javascript:alert(1)", "ftp://x.example/a", "https:///alert(1)", ""):
        with pytest.raises(ValueError):
            canonicalize_url(bad)
