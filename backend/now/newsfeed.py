"""The news list of the entry screen: static JSON built from the feeds, no database.

Design: docs/superpowers/specs/2026-12-29-now-entry-screen-design.md. An item leaves seven days
after its publication date. Nothing here may print a title or an extract: the job's log is public.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, get_args
from urllib.parse import urlsplit

from pydantic import BaseModel

from now.ingest import FUTURE_SLACK, FeedItem, _canonical_or_none, _extract
from now.registry import Category, SourceEntry

KEEP = timedelta(days=7)
PER_CATEGORY = 200
LATEST = 100
HEAD = 30  # the first rows of "Todo", where one busy source must not fill the screen
PER_SOURCE_IN_HEAD = 3


class Item(BaseModel):
    url: str
    title: str
    source: str
    language: str
    category: Category
    published: datetime
    extract: str


def _listed(entry: SourceEntry) -> bool:
    return entry.category is not None and entry.news_use != "none"


def build_items(entry: SourceEntry, fetched: list[FeedItem], now: datetime) -> list[Item]:
    if not _listed(entry):
        return []
    items = []
    for it in fetched:
        url = _canonical_or_none(it.url)
        title = _extract(it.title)
        # an undated item could never expire honestly: it would look new on every run
        if url is None or not title or it.published_at is None:
            continue
        published = now if it.published_at > now + FUTURE_SLACK else it.published_at
        if published < now - KEEP:
            continue
        assert entry.category is not None
        items.append(
            Item(
                url=url,
                title=title,
                source=entry.id,
                language=entry.language,
                category=entry.category,
                published=published,
                extract="" if entry.news_use == "title" else _extract(it.summary),
            )
        )
    return items


def _newest_first(items: list[Item]) -> list[Item]:
    return sorted(items, key=lambda i: (i.published, i.url), reverse=True)


def merge(
    previous: list[Item], fresh: list[Item], registry: list[SourceEntry], now: datetime
) -> list[Item]:
    """What was published plus what the feeds hold now, under today's registry. A URL already
    published keeps its source and date; its words are the newest ones."""
    entries = {e.id: e for e in registry if _listed(e)}
    by_url = {i.url: i for i in previous}
    for item in fresh:
        known = by_url.get(item.url)
        if known is None:
            by_url[item.url] = item
        elif known.source == item.source:
            by_url[item.url] = item.model_copy(update={"published": known.published})
    kept = []
    for item in by_url.values():
        entry = entries.get(item.source)
        if entry is None or item.published < now - KEEP:
            continue
        update: dict[str, Any] = {"category": entry.category, "language": entry.language}
        if entry.news_use == "title":
            update["extract"] = ""
        kept.append(item.model_copy(update=update))
    return _newest_first(kept)


def latest(items: list[Item]) -> list[Item]:
    """The rows of "Todo": newest first, at most three per source among the first thirty."""
    head: list[Item] = []
    later: list[Item] = []
    per_source: dict[str, int] = {}
    for item in _newest_first(items):
        if len(head) < HEAD and per_source.get(item.source, 0) < PER_SOURCE_IN_HEAD:
            per_source[item.source] = per_source.get(item.source, 0) + 1
            head.append(item)
        else:
            later.append(item)
    return (head + later)[:LATEST]


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _profile(entry: SourceEntry) -> dict[str, object]:
    feed = urlsplit(entry.feed_url)
    return {
        **entry.model_dump(
            include={
                "id",
                "name",
                "country",
                "language",
                "type",
                "quality",
                "category",
                "ownership",
                "editorial_line",
                "provenance",
            }
        ),
        "site": f"{feed.scheme}://{feed.hostname}",
    }


def write_files(
    out: Path, items: list[Item], failed: list[str], registry: list[SourceEntry], now: datetime
) -> None:
    ordered = _newest_first(items)

    def rows(some: list[Item]) -> list[dict[str, object]]:
        return [i.model_dump(mode="json") for i in some]

    _write(out / "news" / "latest.json", rows(latest(ordered)))
    for category in get_args(Category):
        mine = [i for i in ordered if i.category == category]
        _write(out / "news" / f"{category}.json", rows(mine[:PER_CATEGORY]))
    _write(
        out / "news" / "status.json",
        {
            "at": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "feeds": sum(_listed(e) for e in registry),
            "failed": sorted(failed),
        },
    )
    _write(out / "sources.json", [_profile(e) for e in registry])
