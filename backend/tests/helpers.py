from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from now.registry import SourceEntry

FEEDS = Path(__file__).parent / "fixtures" / "feeds"


def make_source(
    id: str = "src-a", feed_url: str = "https://a.example/rss.xml", **over: Any
) -> SourceEntry:
    data: dict[str, Any] = {
        "id": id,
        "name": id.upper(),
        "country": "GB",
        "language": "en",
        "type": "public",
        "ownership": "test",
        "editorial_line": "test",
        "quality": "high",
        "provenance": "test fixture",
        "access_policy": "link_only",
        "feed_url": feed_url,
    }
    data.update(over)
    if data["access_policy"] != "link_only":
        data.setdefault("reader_hosts", ["a.example"])
    return SourceEntry(**data)


def feed_bytes(name: str) -> bytes:
    return (FEEDS / name).read_bytes()


# The feed fixtures are dated 2026-12-08. The worker reads the clock to decide what is too old to
# keep (30 days), what is recent enough to classify and summarise (72 hours): with the real clock
# those tests went red three days after the fixtures were written. They run at this moment instead.
FIXTURE_NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


class FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz: Any = None) -> "FrozenDatetime":
        moment = FIXTURE_NOW if tz else FIXTURE_NOW.replace(tzinfo=None)
        return (
            cls.fromtimestamp(moment.timestamp(), tz)
            if tz
            else cls.fromtimestamp(moment.timestamp())
        )


def freeze_app_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every `datetime.now()` the pipeline modules read is FIXTURE_NOW (the database's own now() is not)."""
    from now import ingest, topics, worker

    for module in (ingest, topics, worker):
        monkeypatch.setattr(module, "datetime", FrozenDatetime)
