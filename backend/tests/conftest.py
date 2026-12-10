import os
import socket
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from alembic import command
from now import netguard

os.environ.setdefault("NOW_EMBEDDER", "hash")
BACKEND = Path(__file__).resolve().parent.parent
# The suite downgrades the schema and truncates every table: it must never inherit the
# application's DATABASE_URL, so it has its own variable and refuses a non-test database.
TEST_URL = os.environ.get(
    "NOW_TEST_DATABASE_URL", "postgresql+psycopg://now:now@localhost:5432/now_test"
)
if not make_url(TEST_URL).database or not (make_url(TEST_URL).database or "").endswith("_test"):
    raise RuntimeError("NOW_TEST_DATABASE_URL must point at a database whose name ends in _test")


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    eng = create_engine(TEST_URL)
    cfg = alembic_config(TEST_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE story_summaries, articles, stories, raw_items, deleted_urls, sources RESTART IDENTITY CASCADE"
            )
        )
    with Session(engine) as s:
        yield s


@pytest.fixture(autouse=True)
def offline_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never touch the network: *.example names resolve to a public address; numeric
    forms and localhost go through the real resolver so the SSRF guard is exercised for real."""
    real = netguard.getaddrinfo

    def fake(host: str) -> list[tuple[int, int, int, str, tuple[str, int]]]:
        if host.endswith(".example"):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
        return real(host)

    monkeypatch.setattr(netguard, "getaddrinfo", fake)


@pytest.fixture(autouse=True)
def fresh_streamed_mock_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make MockTransport behave like a network: every request gets a fresh, still-unread
    response whose body is the RAW bytes (a Response built with content= is read at
    construction, which would decode gzip up front and cannot be streamed twice)."""
    original = httpx.MockTransport.handle_request

    def handle_request(self: httpx.MockTransport, request: httpx.Request) -> httpx.Response:
        resp = original(self, request)
        if isinstance(resp.stream, httpx.ByteStream):
            raw = b"".join(resp.stream)
            return httpx.Response(
                resp.status_code,
                headers=resp.headers,
                stream=httpx.ByteStream(raw),
                extensions=resp.extensions,
            )
        return resp

    monkeypatch.setattr(httpx.MockTransport, "handle_request", handle_request)
