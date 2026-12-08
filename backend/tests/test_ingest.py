from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import httpx
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from now.ingest import (
    DomainLimiter,
    FeedItem,
    FetchState,
    fetch_feed,
    ingest_sources,
    store_items,
)
from now.models import Article, RawItem, Source
from tests.helpers import feed_bytes, make_source


def client_for(
    handler: httpx.MockTransport | None = None, **routes: httpx.Response
) -> httpx.Client:
    def h(request: httpx.Request) -> httpx.Response:
        return routes[request.url.host]

    return httpx.Client(transport=handler or httpx.MockTransport(h))


def ok(name: str, **headers: str) -> httpx.Response:
    return httpx.Response(200, content=feed_bytes(name), headers=headers)


def item(url: str = "https://a.example/news/quake", guid: str = "g1", **over: object) -> FeedItem:
    base = {
        "guid": guid,
        "url": url,
        "title": "Quake",
        "published_at": datetime(2026, 12, 8, tzinfo=UTC),
        "summary": "s",
    }
    base.update(over)
    return FeedItem(**base)  # type: ignore[arg-type]


def count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Article)) or 0


def test_fetch_feed_parses_items() -> None:
    res = fetch_feed(make_source(), client_for(**{"a.example": ok("valid.xml", ETag='"v1"')}), None)
    assert res.status == "ok"
    assert [i.title for i in res.items] == ["Quake hits coast", "Markets fall"]
    assert res.etag == '"v1"'


def test_store_items_is_idempotent(session: Session) -> None:
    src = make_source()
    assert store_items(session, src, [item()]) == 1
    assert store_items(session, src, [item()]) == 0
    assert count(session) == 1


def test_tracking_variants_dedupe(session: Session) -> None:
    src = make_source()
    n = store_items(session, src, [item(), item("https://a.example/news/quake?utm_source=x", "g2")])
    assert n == 1


def test_concurrent_store_same_url_yields_one_row(engine: Engine, session: Session) -> None:
    src = make_source()
    barrier = Barrier(2)

    def worker() -> int:
        with Session(engine) as s:
            barrier.wait()
            return store_items(s, src, [item()])

    with ThreadPoolExecutor(2) as pool:
        results = [f.result() for f in [pool.submit(worker), pool.submit(worker)]]
    assert sorted(results) == [0, 1]
    assert count(session) == 1
    assert session.scalar(select(func.count()).select_from(RawItem)) == 1


def test_malformed_xml_returns_error_not_raise() -> None:
    res = fetch_feed(make_source(), client_for(**{"a.example": ok("malformed.xml")}), None)
    assert res.status == "error"
    assert res.items == []


def test_item_without_date_uses_fetched_at(session: Session) -> None:
    res = fetch_feed(make_source(), client_for(**{"a.example": ok("nodates.xml")}), None)
    assert res.items[0].published_at is None
    store_items(session, make_source(), res.items)
    art = session.scalars(select(Article)).one()
    assert abs(art.published_at - datetime.now(UTC)) < timedelta(minutes=1)


def test_429_triggers_backoff_and_does_not_block_other_sources(session: Session) -> None:
    slow = make_source("slow", "https://slow.example/rss.xml")
    fine = make_source("fine", "https://fine.example/rss.xml")
    client = client_for(
        **{
            "slow.example": httpx.Response(429, headers={"Retry-After": "120"}),
            "fine.example": ok("valid.xml"),
        }
    )
    now = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
    results = ingest_sources(
        session,
        [slow, fine],
        client,
        now=now,
        limiter=DomainLimiter(0, lambda: 0.0, lambda s: None),
    )
    assert results["slow"].status == "error"
    assert results["fine"].status == "ok"
    row = session.get(Source, "slow")
    assert row is not None
    assert row.failures == 1
    assert row.next_attempt_at is not None and row.next_attempt_at >= now + timedelta(seconds=120)
    assert count(session) == 2
    again = ingest_sources(
        session,
        [slow],
        client,
        now=now + timedelta(seconds=10),
        limiter=DomainLimiter(0, lambda: 0.0, lambda s: None),
    )
    assert "slow" not in again  # still in backoff, not requested


def test_not_modified_skips_parsing() -> None:
    seen: dict[str, str] = {}

    def h(request: httpx.Request) -> httpx.Response:
        seen["inm"] = request.headers.get("If-None-Match", "")
        return httpx.Response(304)

    res = fetch_feed(
        make_source(), httpx.Client(transport=httpx.MockTransport(h)), FetchState(etag='"v1"')
    )
    assert res.status == "not_modified"
    assert res.items == []
    assert seen["inm"] == '"v1"'


def test_domain_rate_limit_spaces_requests() -> None:
    t = [100.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        t[0] += s

    limiter = DomainLimiter(2.0, lambda: t[0], sleep)
    limiter.wait("https://a.example/x")
    limiter.wait("https://a.example/y")
    limiter.wait("https://b.example/z")
    assert slept == [2.0]
