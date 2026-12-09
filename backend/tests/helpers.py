from pathlib import Path
from typing import Any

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
