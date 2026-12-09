"""Findings F3 (tail), F5, F10, F11, F12, F13, N5 of docs/reviews/phase1-risk-review.md."""

import re
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from now.api import create_app
from now.models import Article, Source
from now.opml import OpmlFeed, source_id_for
from now.reader import ReaderFailed, ReaderRefused, fetch_reader
from tests.helpers import make_source
from tests.test_reader import PAGE, URL, Recorder, seed_article

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
H = {"authorization": "Bearer t"}


def opml(*urls: str) -> bytes:
    rows = "".join(
        f'<outline type="rss" text="Feed {i}" xmlUrl="{u}"/>' for i, u in enumerate(urls)
    )
    return f"<opml><body>{rows}</body></opml>".encode()


# ------------------------------------------------------------------ F5, F3 tail, F12


def test_sources_never_publishes_feed_urls_of_imported_sources(
    engine: Engine, session: Session
) -> None:
    session.add(
        Source(
            id="opml-p",
            name="Patreon",
            feed_url="https://patreon.example/feed?token=SECRET123",
            access_policy="link_only",
        )
    )
    session.commit()
    body = TestClient(create_app(engine, [make_source(id="gb-a")])).get("/sources").json()
    assert "SECRET123" not in str(body)
    by_id = {s["id"]: s for s in body["sources"]}
    assert by_id["gb-a"]["feed_url"] == "https://a.example/rss.xml"
    assert "feed_url" not in by_id["opml-p"] and by_id["opml-p"]["host"] == "patreon.example"


def test_sources_are_paginated(engine: Engine, session: Session) -> None:
    session.add_all(
        [
            Source(
                id=f"opml-{i}",
                name=f"S{i}",
                feed_url=f"https://f{i}.example/r",
                access_policy="link_only",
            )
            for i in range(5)
        ]
    )
    session.commit()
    client = TestClient(create_app(engine, []))
    body = client.get("/sources", params={"limit": 2, "offset": 1}).json()
    assert (body["total"], len(body["sources"]), body["limit"], body["offset"]) == (5, 2, 2, 1)
    assert [s["id"] for s in body["sources"]] == ["opml-1", "opml-2"]
    assert client.get("/sources", params={"limit": 100000}).status_code == 422


@pytest.mark.parametrize("bad", ["99999999999999999999", "0", "-1"])
def test_story_id_out_of_range_is_422_not_500(engine: Engine, session: Session, bad: str) -> None:
    assert TestClient(create_app(engine, [])).get(f"/stories/{bad}").status_code == 422


# ------------------------------------------------------------------ F13: OPML ids


def test_opml_import_normalizes_urls_and_survives_id_collisions(
    engine: Engine, session: Session
) -> None:
    client = TestClient(create_app(engine, [], admin_token="t"))
    first = client.post("/sources/opml", content=opml("https://f.example/rss"), headers=H)
    assert first.json() == {"created": 1, "skipped": 0}
    same = client.post("/sources/opml", content=opml("https://F.example/rss/"), headers=H)
    assert same.json() == {"created": 0, "skipped": 1}
    squat_id = source_id_for(OpmlFeed("Feed 0", "https://other.example/rss"))
    assert re.fullmatch(r"opml-[a-z0-9-]+-[0-9a-f]{12}", squat_id)
    session.add(
        Source(
            id=squat_id, name="x", feed_url="https://squatter.example/r", access_policy="link_only"
        )
    )
    session.commit()
    clash = client.post("/sources/opml", content=opml("https://other.example/rss"), headers=H)
    assert clash.status_code == 200 and clash.json() == {"created": 0, "skipped": 1}


# ------------------------------------------------------------------ N5: admin token


def test_admin_token_needs_bearer_scheme_and_failures_are_rate_limited(
    engine: Engine, session: Session
) -> None:
    clock = [NOW]
    client = TestClient(create_app(engine, [], admin_token="s3cret", now=lambda: clock[0]))
    body = opml("https://f.example/rss")
    assert (
        client.post("/sources/opml", content=body, headers={"authorization": "s3cret"}).status_code
        == 401
    )
    wrong = {"authorization": "Bearer nope"}
    for _ in range(9):
        assert client.post("/sources/opml", content=body, headers=wrong).status_code == 401
    right = {"authorization": "Bearer s3cret"}
    blocked = client.post("/sources/opml", content=body, headers=right)
    assert blocked.status_code == 429 and "retry-after" in blocked.headers
    clock[0] = NOW + timedelta(minutes=6)
    assert client.post("/sources/opml", content=body, headers=right).status_code == 200


# ------------------------------------------------------------------ F10: /read hygiene


def test_read_does_not_hold_a_db_connection_while_fetching(
    engine: Engine, session: Session
) -> None:
    seed_article(session)
    held: list[int] = []
    rec = Recorder()

    def handler(req: httpx.Request) -> httpx.Response:
        held.append(engine.pool.checkedout())  # type: ignore[attr-defined]
        return rec(req)

    client = TestClient(
        create_app(
            engine,
            [make_source(access_policy="reader_transient")],
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
    )
    assert client.get("/read", params={"url": URL}).status_code == 200
    assert held and max(held) == 0


def test_read_is_rate_limited_per_client(engine: Engine, session: Session) -> None:
    seed_article(session, policy="link_only")
    app = create_app(engine, [make_source(access_policy="link_only")], now=lambda: NOW)
    client = TestClient(app)
    codes = [client.get("/read", params={"url": URL}).status_code for _ in range(31)]
    assert codes[:30] == [403] * 30 and codes[30] == 429


def test_robots_txt_is_cached_across_reads_of_the_same_origin(
    engine: Engine, session: Session
) -> None:
    seed_article(session)
    session.add(
        Article(
            source_id="src-a",
            canonical_url="https://a.example/news/other",
            title="Other",
            published_at=NOW,
            extract="e",
        )
    )
    session.commit()
    rec = Recorder()
    client = TestClient(
        create_app(
            engine,
            [make_source(access_policy="reader_transient")],
            client=rec.client(),
            now=lambda: NOW,
        )
    )
    assert client.get("/read", params={"url": URL}).status_code == 200
    assert client.get("/read", params={"url": "https://a.example/news/other"}).status_code == 200
    assert rec.requests.count("https://a.example/robots.txt") == 1


def test_reader_stops_reading_an_oversized_page() -> None:
    consumed: list[int] = []

    def chunks() -> object:
        for i in range(10):
            consumed.append(i)
            yield b"x" * 1_048_576

    rec = Recorder(page=httpx.Response(200, content=chunks()))  # type: ignore[arg-type]
    with pytest.raises(ReaderFailed, match="too large"):
        fetch_reader(URL, make_source(access_policy="reader_transient"), rec.client())
    assert len(consumed) <= 3


# ------------------------------------------------------------------ F11: robots wildcards


@pytest.mark.parametrize(
    ("rules", "path"),
    [
        ("Disallow: /*.pdf$", "/news/a.pdf"),
        ("Disallow: /private/*/secret", "/private/x/secret"),
        ("Disallow: /*?print", "/news/x?print=1"),
    ],
)
def test_robots_wildcards_are_honoured(rules: str, path: str) -> None:
    rec = Recorder(robots=httpx.Response(200, text=f"User-agent: *\n{rules}\n"))
    with pytest.raises(ReaderRefused):
        fetch_reader(
            f"https://a.example{path}", make_source(access_policy="reader_transient"), rec.client()
        )
    assert rec.requests == ["https://a.example/robots.txt"]


def test_robots_longest_match_allow_beats_disallow() -> None:
    robots = httpx.Response(200, text="User-agent: *\nDisallow: /news\nAllow: /news/quake\n")
    res = fetch_reader(
        URL, make_source(access_policy="reader_transient"), Recorder(robots=robots).client()
    )
    assert "Zebra-quartz" in res.text and PAGE
