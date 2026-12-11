from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session

from now.api import create_app
from now.ingest import ensure_source
from now.models import Article
from now.reader import ReaderFailed, ReaderRefused, fetch_reader
from tests.helpers import make_source

URL = "https://a.example/news/quake"
BODY = "Zebra-quartz marker sentence that must never reach the database."
PAGE = f"""<html><head><title>Quake hits coast</title></head><body>
<nav>menu menu</nav><article><h1>Quake hits coast</h1>
<p>{BODY} The earthquake struck at dawn and damaged several buildings along the coast, officials said.</p>
<p>Rescue teams were sent to the area and hospitals prepared for casualties after the strong tremor.</p>
</article></body></html>"""


class Recorder:
    def __init__(self, robots: httpx.Response | None = None, page: httpx.Response | None = None):
        self.requests: list[str] = []
        self.robots = robots or httpx.Response(404)
        self.page = page or httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(str(request.url))
        return self.robots if request.url.path == "/robots.txt" else self.page

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))


def seed_article(session: Session, policy: str = "reader_transient") -> None:
    ensure_source(session, make_source(access_policy=policy))
    session.add(
        Article(
            source_id="src-a",
            canonical_url=URL,
            title="Quake hits coast",
            published_at=datetime(2026, 12, 8, tzinfo=UTC),
            extract="Short extract.",
        )
    )
    session.commit()


def table_dump(engine: Engine) -> str:
    """Every text-like value in every table, to look for third-party text."""
    out: list[str] = []
    with engine.connect() as conn:
        for name in inspect(engine).get_table_names():
            out.append(str(conn.execute(text(f'SELECT t::text FROM "{name}" t')).fetchall()))
    return "\n".join(out)


def test_fetch_reader_extracts_text_when_allowed() -> None:
    rec = Recorder()
    res = fetch_reader(URL, make_source(access_policy="reader_transient"), rec.client())
    assert BODY in res.text
    assert res.title == "Quake hits coast"
    assert "menu menu" not in res.text


def test_read_refused_for_link_only_source(engine: Engine, session: Session) -> None:
    seed_article(session, policy="link_only")
    rec = Recorder()
    client = TestClient(
        create_app(engine, [make_source(access_policy="link_only")], client=rec.client())
    )
    before = table_dump(engine)
    resp = client.get("/read", params={"url": URL})
    assert resp.status_code == 403
    assert rec.requests == []  # the page was never requested
    assert table_dump(engine) == before


def test_read_refused_when_robots_disallow(engine: Engine, session: Session) -> None:
    seed_article(session)
    rec = Recorder(robots=httpx.Response(200, text="User-agent: *\nDisallow: /news\n"))
    client = TestClient(
        create_app(engine, [make_source(access_policy="reader_transient")], client=rec.client())
    )
    resp = client.get("/read", params={"url": URL})
    assert resp.status_code == 403
    assert rec.requests == ["https://a.example/robots.txt"]
    with pytest.raises(ReaderRefused):
        fetch_reader(URL, make_source(access_policy="reader_transient"), rec.client())


def test_read_does_not_persist_text(engine: Engine, session: Session) -> None:
    seed_article(session)
    client = TestClient(
        create_app(
            engine, [make_source(access_policy="reader_transient")], client=Recorder().client()
        )
    )
    resp = client.get("/read", params={"url": URL})
    assert resp.status_code == 200
    assert BODY in resp.json()["text"]
    assert "Zebra-quartz" not in table_dump(engine)


def test_read_unknown_url_is_404_and_requests_nothing(engine: Engine, session: Session) -> None:
    rec = Recorder()
    client = TestClient(
        create_app(engine, [make_source(access_policy="reader_transient")], client=rec.client())
    )
    assert client.get("/read", params={"url": "http://169.254.169.254/latest"}).status_code == 404
    assert rec.requests == []


def test_robots_5xx_refuses_and_4xx_allows() -> None:
    src = make_source(access_policy="reader_transient")
    with pytest.raises(ReaderRefused):
        fetch_reader(URL, src, Recorder(robots=httpx.Response(503)).client())
    assert fetch_reader(URL, src, Recorder(robots=httpx.Response(403)).client()).text


def test_cross_host_redirect_is_refused() -> None:
    page = httpx.Response(302, headers={"location": "https://evil.example/x"})
    with pytest.raises(ReaderRefused):
        fetch_reader(
            URL, make_source(access_policy="reader_transient"), Recorder(page=page).client()
        )


def test_unextractable_page_fails_without_text() -> None:
    page = httpx.Response(200, text="<html><body></body></html>")
    with pytest.raises(ReaderFailed):
        fetch_reader(
            URL, make_source(access_policy="reader_transient"), Recorder(page=page).client()
        )


def test_read_does_not_download_the_article_vector(engine: Engine, session: Session) -> None:
    """Task 30: the vector (1.5 KB stored, 4.7 KB on the wire) is not needed to open an article."""
    import re

    from sqlalchemy import event

    seed_article(session)
    session.expire_all()
    client = TestClient(
        create_app(
            engine, [make_source(access_policy="reader_transient")], client=Recorder().client()
        )
    )
    selected: list[str] = []

    def spy(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        selected.append(re.split(r"\sFROM\s", statement, maxsplit=1)[0])

    event.listen(engine, "after_cursor_execute", spy)
    try:
        assert client.get("/read", params={"url": URL}).status_code == 200
    finally:
        event.remove(engine, "after_cursor_execute", spy)
    assert selected and not any("articles.embedding" in head for head in selected)
