"""The news list of the entry screen: static JSON built from the feeds, no database.

Design: docs/superpowers/specs/2026-12-29-now-entry-screen-design.md. An item leaves seven days
after its publication date. Nothing here may print a title or an extract: the job's log is public.
"""

import argparse
import json
import shutil
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, get_args
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, TypeAdapter

from now.ingest import (
    FUTURE_SLACK,
    HARD_FETCH_S,
    INGEST_WORKERS,
    DomainLimiter,
    FeedItem,
    FetchResult,
    _canonical_or_none,
    _extract,
    fetch_feed,
)
from now.registry import Category, SourceEntry, load_registry

KEEP = timedelta(days=7)
PER_CATEGORY = 200
LATEST = 100
HEAD = 30  # the first rows of "Todo", where one busy source must not fill the screen
PER_SOURCE_IN_HEAD = 3
REGISTRY = Path(__file__).resolve().parents[2] / "sources" / "sources.yaml"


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
        # a future date waits until it arrives: re-dated to "now" it would return on every run
        published = it.published_at
        if published > now + FUTURE_SLACK or published < now - KEEP:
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
                # twice: a summary with escaped markup holds tags after the first pass
                extract="" if entry.news_use == "title" else _extract(_extract(it.summary)),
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
    by_url = {i.url: i for i in previous if i.source in entries}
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
            "categories": list(get_args(Category)),
        },
    )
    _write(out / "sources.json", [_profile(e) for e in registry])


class ReadBackError(Exception):
    """What is published could not be read, so publishing now would lose it."""


def read_previous(base: str, client: httpx.Client) -> list[Item]:
    def read(name: str) -> object:
        try:
            response = client.get(f"{base.rstrip('/')}/news/{name}.json", timeout=30.0)
            # a static host answers a missing file with the app's own page and status 200
            if response.status_code != 200 or "json" not in response.headers.get(
                "content-type", ""
            ):
                raise ReadBackError(f"{name}.json: HTTP {response.status_code}, not the file")
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ReadBackError(f"{name}.json: {type(exc).__name__}") from exc

    status = read("status")
    # a category added since that publication has no file yet
    published = status.get("categories") if isinstance(status, dict) else None
    rows = TypeAdapter(list[Item])
    items: list[Item] = []
    for category in get_args(Category):
        if published is not None and category not in published:
            continue
        try:
            items += rows.validate_python(read(category))
        except ValueError as exc:  # the message would quote the rows
            raise ReadBackError(f"{category}.json: unexpected content") from exc
    return items


def fetch_all(
    registry: list[SourceEntry], client: httpx.Client, now: datetime
) -> tuple[list[Item], dict[str, str]]:
    """Every listed feed, several at a time and one request at a time per host. Whatever one feed
    does is contained. Returns the items and, per failed source, why."""
    limiter = DomainLimiter(1.0)

    def one(entry: SourceEntry, fetching: dict[str, float]) -> tuple[list[Item], str | None]:
        try:
            with limiter.slot(entry.feed_url):
                fetching[entry.id] = time.monotonic()
                result: FetchResult = fetch_feed(entry, client, None)
            if result.status == "error":
                return [], result.error or "error"
            return build_items(entry, result.items, now), None
        except Exception as exc:  # noqa: BLE001 - containment boundary
            return [], f"unexpected {type(exc).__name__}"  # type only: messages can quote the feed

    listed = [e for e in registry if _listed(e)]
    done: dict[str, tuple[list[Item], str | None]] = {}
    fetching: dict[str, float] = {}

    def run(entry: SourceEntry) -> None:
        done[entry.id] = one(entry, fetching)

    # Daemon threads and not a pool: a server that trickles its headers never trips a timeout, and
    # a pool is joined at exit. A source past HARD_FETCH_S is left behind and its place is reused.
    waiting = list(listed)
    running: dict[str, tuple[threading.Thread, float]] = {}
    while waiting or running:
        while waiting and len(running) < INGEST_WORKERS:
            entry = waiting.pop(0)
            thread = threading.Thread(target=run, args=(entry,), daemon=True)
            running[entry.id] = (thread, time.monotonic())
            thread.start()
        time.sleep(0.02)
        clock = time.monotonic()
        for source_id, (thread, spawned) in list(running.items()):
            since = fetching.get(source_id)
            # the second limit is for a source still waiting for a host that an abandoned one holds
            late = clock - since > HARD_FETCH_S if since else clock - spawned > 2 * HARD_FETCH_S
            if late or not thread.is_alive():
                del running[source_id]

    items: list[Item] = []
    failed: dict[str, str] = {}
    for entry in listed:
        got, error = done.get(entry.id, ([], "no answer in time"))
        items += got
        if error:
            failed[entry.id] = error
        elif not got:
            print(f"no items: {entry.id}")
    return items, failed


def main(argv: list[str] | None = None, client: httpx.Client | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m now.newsfeed")
    parser.add_argument("out", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--previous", help="address of the site whose news files are merged in")
    source.add_argument("--first-run", action="store_true", help="nothing is published yet")
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    args = parser.parse_args(argv)
    registry = load_registry(args.registry)
    http = client or httpx.Client()
    now = datetime.now(UTC)
    try:
        previous = [] if args.first_run else read_previous(args.previous, http)
    except ReadBackError as exc:
        print(f"nothing written, cannot read what is published: {exc}", file=sys.stderr)
        return 1
    fresh, failed = fetch_all(registry, http, now)
    for source_id, why in sorted(failed.items()):
        print(f"failed: {source_id} ({why})")
    listed = sum(_listed(e) for e in registry)
    if 2 * len(failed) > listed:
        print(f"nothing written: {len(failed)} of {listed} feeds failed", file=sys.stderr)
        return 1
    items = merge(previous, fresh, registry, now)
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out) as made:
        write_files(Path(made), items, list(failed), registry, now)
        shutil.rmtree(args.out / "news", ignore_errors=True)
        (Path(made) / "news").rename(args.out / "news")
        (Path(made) / "sources.json").replace(args.out / "sources.json")
    print(f"{len(items)} items from {listed - len(failed)} of {listed} feeds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
