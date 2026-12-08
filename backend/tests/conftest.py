import os
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from alembic import command
from now import netguard

os.environ.setdefault("NOW_EMBEDDER", "hash")
BACKEND = Path(__file__).resolve().parent.parent
TEST_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://now:now@localhost:5432/now_test")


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
                "TRUNCATE story_summaries, articles, stories, raw_items, sources RESTART IDENTITY CASCADE"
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
