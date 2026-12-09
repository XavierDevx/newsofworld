"""Regression tests for the critical findings F1, F2 and F3 of docs/reviews/phase1-risk-review.md."""

import socket
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from now import ingest, netguard
from now.api import create_app
from now.cluster import assign_pending
from now.config import Settings
from now.ingest import (
    BACKOFF_MAX_S,
    DomainLimiter,
    _backoff,
    _parse_retry_after,
    fetch_feed,
    ingest_sources,
    store_items,
)
from now.models import EMBEDDING_DIM, Article, Source
from now.netguard import is_public_host
from now.opml import parse_opml
from now.reader import ReaderRefused, fetch_reader
from tests.helpers import make_source
from tests.test_ingest import client_for, count, item, ok

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


# ---------------------------------------------------------------- F1: poison pills


def test_store_items_skips_poison_urls_and_keeps_good_ones(session: Session) -> None:
    items = [
        item(url="http://[abc/x", guid="1"),
        item(url="https://a.example/" + "x" * 5000, guid="2"),
        item(url="ftp://a.example/f", guid="3"),
        item(url="", guid="4"),
        item(url="https://a.example/ok", guid="5"),
    ]
    assert store_items(session, make_source(), items, now=NOW) == 1
    assert count(session) == 1


def test_store_items_replaces_future_dates_and_skips_ancient_ones(session: Session) -> None:
    def at(name: str, when: datetime) -> ingest.FeedItem:
        return item(url=f"https://a.example/{name}", guid=name, published_at=when)

    items = [
        at("old", datetime(1, 1, 1, tzinfo=UTC)),
        at("stale", NOW - timedelta(days=40)),
        at("future", datetime(9998, 1, 1, tzinfo=UTC)),
        at("fresh", NOW - timedelta(days=2)),
    ]
    assert store_items(session, make_source(), items, now=NOW) == 2
    got = {
        a.canonical_url.rsplit("/", 1)[1]: a.published_at for a in session.scalars(select(Article))
    }
    assert got == {"future": NOW, "fresh": NOW - timedelta(days=2)}


@pytest.mark.parametrize("value", ["inf", "nan", "-5", "1e20", "1e400"])
def test_retry_after_can_never_overflow_the_backoff(value: str) -> None:
    assert _backoff(1, _parse_retry_after(value)) <= timedelta(seconds=BACKOFF_MAX_S)


def test_unexpected_error_in_one_source_does_not_stop_the_others(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    a = make_source("a", "https://a.example/rss.xml")
    b = make_source("b", "https://b.example/rss.xml")
    real = ingest.store_items

    def boom(sess: Session, source: object, items: object, **kw: object) -> int:
        if getattr(source, "id", "") == "a":
            raise RuntimeError("secret detail http://x/?token=abc")
        return real(sess, source, items, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(ingest, "store_items", boom)
    client = client_for(**{"a.example": ok("valid.xml"), "b.example": ok("wire_b.xml")})
    results = ingest_sources(session, [a, b], client, now=NOW, limiter=DomainLimiter(0))
    assert results["a"].status == "error"
    assert "secret" not in (results["a"].error or "") and "token" not in (results["a"].error or "")
    assert results["b"].status == "ok"
    row = session.get(Source, "a")
    assert row is not None and row.failures == 1 and row.next_attempt_at is not None
    assert count(session) == 1


def test_assign_pending_skips_an_unprocessable_article(session: Session) -> None:
    from now.ingest import ensure_source

    ensure_source(session, make_source())
    vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    vec[0] = 1.0

    def art(name: str, when: datetime) -> Article:
        return Article(
            source_id="src-a",
            canonical_url=f"https://a.example/{name}",
            title=name,
            published_at=when,
            extract="",
            embedding=vec,
        )

    bad, good = art("bad", datetime(1, 1, 1, tzinfo=UTC)), art("good", NOW)
    session.add_all([bad, good])
    session.commit()
    assert assign_pending(session) == 1
    session.refresh(bad)
    session.refresh(good)
    assert bad.story_id is None and good.story_id is not None


# ---------------------------------------------------------------- F2: SSRF


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1", "2130706433", "0x7f.1", "127.1", "0177.0.0.1", "0", "169.254.169.254",
        "::1", "10.0.0.5", "192.168.1.1", "100.64.0.1", "localhost",
    ],
)  # fmt: skip
def test_is_public_host_rejects_private_and_legacy_numeric_forms(host: str) -> None:
    assert not is_public_host(host)


def test_is_public_host_accepts_public_literal_and_resolved_names() -> None:
    assert is_public_host("93.184.216.34")
    assert is_public_host("news.example")


def _answers(*addrs: str) -> object:
    def fake(host: str) -> list[tuple[int, int, int, str, tuple[str, int]]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 0)) for a in addrs]

    return fake


def test_name_resolving_to_private_or_mixed_addresses_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(netguard, "getaddrinfo", _answers("10.0.0.1"))
    assert not is_public_host("evil.example")
    monkeypatch.setattr(netguard, "getaddrinfo", _answers("93.184.216.34", "127.0.0.1"))
    assert not is_public_host("mixed.example")


def test_unresolvable_host_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(host: str) -> list[object]:
        raise socket.gaierror("no such host")

    monkeypatch.setattr(netguard, "getaddrinfo", fail)
    assert not is_public_host("nowhere.example")


def _recording_client(handler_response: httpx.Response) -> tuple[httpx.Client, list[str]]:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        return handler_response

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_fetch_feed_refuses_redirect_to_private_address() -> None:
    redirect = httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})
    client, seen = _recording_client(redirect)
    res = fetch_feed(make_source(), client, None)
    assert res.status == "error"
    assert "169.254" not in (res.error or "")
    assert seen == ["https://a.example/rss.xml"]  # the metadata address was never requested


def test_fetch_feed_refuses_private_feed_url_without_requesting_it() -> None:
    client, seen = _recording_client(httpx.Response(200))
    res = fetch_feed(make_source(feed_url="http://127.1:5432/"), client, None)
    assert res.status == "error" and seen == []


def test_fetch_feed_follows_public_redirects_and_caps_loops() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "a.example":
            return httpx.Response(301, headers={"location": "https://a2.example/feed"})
        return ok("valid.xml")

    res = fetch_feed(make_source(), httpx.Client(transport=httpx.MockTransport(handler)), None)
    assert res.status == "ok" and len(res.items) == 2
    loop, seen = _recording_client(httpx.Response(302, headers={"location": "/again"}))
    assert fetch_feed(make_source(), loop, None).status == "error"
    assert len(seen) <= 6


def test_reader_refuses_private_target(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(netguard, "getaddrinfo", _answers("10.0.0.1"))
    client, seen = _recording_client(httpx.Response(200, text="<html></html>"))
    with pytest.raises(ReaderRefused):
        fetch_reader("https://a.example/n", make_source(access_policy="reader_transient"), client)
    assert seen == []


@pytest.mark.parametrize(
    "url",
    [
        "http://2130706433/rss", "http://0x7f.1/rss", "http://127.1:5432/", "http://0177.0.0.1/",
        "http://0/", "http://[::1]/rss", "http://10.0.0.1/rss", "http://169.254.169.254/",
    ],
)  # fmt: skip
def test_parse_opml_drops_numeric_forms_of_private_addresses(url: str) -> None:
    xml = f'<opml><body><outline type="rss" text="x" xmlUrl="{url}"/></body></opml>'.encode()
    assert parse_opml(xml) == []


# ---------------------------------------------------------------- F3: unauthenticated writes

OPML = b'<opml><body><outline type="rss" text="F" xmlUrl="https://f.example/rss"/></body></opml>'


def test_opml_import_requires_the_admin_token(engine: Engine, session: Session) -> None:
    client = TestClient(create_app(engine, [], admin_token="s3cret"))
    assert client.post("/sources/opml", content=OPML).status_code == 401
    wrong = {"authorization": "Bearer nope"}
    assert client.post("/sources/opml", content=OPML, headers=wrong).status_code == 401
    right = {"authorization": "Bearer s3cret"}
    assert client.post("/sources/opml", content=OPML, headers=right).json() == {
        "created": 1,
        "skipped": 0,
    }


def test_opml_import_is_disabled_when_no_token_is_configured(
    engine: Engine, session: Session
) -> None:
    client = TestClient(create_app(engine, []))
    resp = client.post("/sources/opml", content=OPML, headers={"authorization": "Bearer "})
    assert resp.status_code == 403
    assert session.scalar(select(func.count()).select_from(Source)) == 0


def test_opml_import_caps_feeds_per_request(engine: Engine, session: Session) -> None:
    rows = "".join(
        f'<outline type="rss" text="f{i}" xmlUrl="https://f{i}.example/rss"/>' for i in range(201)
    )
    client = TestClient(create_app(engine, [], admin_token="t"))
    resp = client.post(
        "/sources/opml",
        content=f"<opml><body>{rows}</body></opml>".encode(),
        headers={"authorization": "Bearer t"},
    )
    assert resp.status_code == 413
    assert session.scalar(select(func.count()).select_from(Source)) == 0


def test_settings_reads_the_admin_token_but_never_prints_it() -> None:
    secret = "s3cret-token-of-16+"
    settings = Settings.from_env({"NOW_ADMIN_TOKEN": secret})
    assert settings.admin_token == secret and secret not in repr(settings)


def test_a_short_admin_token_is_refused_at_startup() -> None:
    with pytest.raises(ValueError, match="at least"):
        Settings.from_env({"NOW_ADMIN_TOKEN": "a"})
