"""Feed ingestion: conditional fetch, resilience, idempotent storage by canonical URL."""

import html
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

import feedparser
import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from now.models import Article, RawItem, Source
from now.registry import SourceEntry
from now.urls import canonicalize_url

EXTRACT_MAX = 300
BACKOFF_BASE_S = 300
BACKOFF_MAX_S = 6 * 3600
USER_AGENT = "NOW-NewsOfWorld/0.1 (+https://github.com/XavaDevx; noncommercial reader)"


@dataclass
class FeedItem:
    guid: str
    url: str
    title: str
    published_at: datetime | None
    summary: str


@dataclass
class FetchState:
    etag: str | None = None
    last_modified: str | None = None


@dataclass
class FetchResult:
    status: Literal["ok", "not_modified", "error"]
    items: list[FeedItem] = field(default_factory=list)
    etag: str | None = None
    last_modified: str | None = None
    error: str | None = None
    retry_after: float | None = None


class DomainLimiter:
    """Enforces a minimum interval between requests to the same domain."""

    def __init__(
        self,
        min_interval: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._last: dict[str, float] = {}

    def wait(self, url: str) -> None:
        domain = urlsplit(url).hostname or ""
        last = self._last.get(domain)
        if last is not None:
            remaining = self.min_interval - (self._clock() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last[domain] = self._clock()


def _parse_retry_after(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def fetch_feed(source: SourceEntry, client: httpx.Client, state: FetchState | None) -> FetchResult:
    headers = {"User-Agent": USER_AGENT}
    if state and state.etag:
        headers["If-None-Match"] = state.etag
    if state and state.last_modified:
        headers["If-Modified-Since"] = state.last_modified
    try:
        resp = client.get(source.feed_url, headers=headers, timeout=20.0, follow_redirects=True)
    except httpx.HTTPError as exc:
        return FetchResult("error", error=f"{type(exc).__name__}: {exc}")
    if resp.status_code == 304:
        return FetchResult("not_modified", etag=state.etag if state else None)
    if resp.status_code >= 400:
        return FetchResult(
            "error",
            error=f"HTTP {resp.status_code}",
            retry_after=_parse_retry_after(resp.headers.get("Retry-After")),
        )
    parsed = feedparser.parse(resp.content)
    if parsed.bozo and not parsed.entries:
        return FetchResult("error", error=f"malformed feed: {parsed.bozo_exception!r}")
    items = []
    for e in parsed.entries:
        url = e.get("link")
        if not url:
            continue
        pp = e.get("published_parsed") or e.get("updated_parsed")
        items.append(
            FeedItem(
                guid=e.get("id") or url,
                url=url,
                title=(e.get("title") or "").strip(),
                published_at=datetime(pp[0], pp[1], pp[2], pp[3], pp[4], pp[5], tzinfo=UTC)
                if pp
                else None,
                summary=e.get("summary", ""),
            )
        )
    return FetchResult(
        "ok",
        items=items,
        etag=resp.headers.get("ETag"),
        last_modified=resp.headers.get("Last-Modified"),
    )


def _extract(summary: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", summary))
    return re.sub(r"\s+", " ", text).strip()[:EXTRACT_MAX]


def ensure_source(session: Session, source: SourceEntry) -> None:
    values = {
        "id": source.id,
        "name": source.name,
        "feed_url": source.feed_url,
        "access_policy": source.access_policy,
        "country": source.country,
        "language": source.language,
        "type": source.type,
    }
    stmt = insert(Source).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["id"], set_={k: v for k, v in values.items() if k != "id"}
    )
    session.execute(stmt)


def store_items(session: Session, source: SourceEntry, items: list[FeedItem]) -> int:
    """Insert new articles idempotently (unique canonical_url). Returns rows created."""
    ensure_source(session, source)
    now = datetime.now(UTC)
    created = 0
    for it in items:
        stmt = (
            insert(Article)
            .values(
                source_id=source.id,
                canonical_url=canonicalize_url(it.url),
                title=it.title,
                published_at=it.published_at or now,
                extract=_extract(it.summary),
            )
            .on_conflict_do_nothing(index_elements=["canonical_url"])
            .returning(Article.id)
        )
        if session.execute(stmt).scalar_one_or_none() is None:
            continue
        created += 1
        session.add(
            RawItem(
                source_id=source.id,
                guid=it.guid,
                payload={
                    "guid": it.guid,
                    "url": it.url,
                    "title": it.title,
                    "published_at": it.published_at.isoformat() if it.published_at else None,
                },
            )
        )
    session.commit()
    return created


def _backoff(failures: int, retry_after: float | None) -> timedelta:
    delay = min(BACKOFF_BASE_S * 2 ** (failures - 1), BACKOFF_MAX_S)
    return timedelta(seconds=max(delay, retry_after or 0))


def ingest_sources(
    session: Session,
    sources: list[SourceEntry],
    client: httpx.Client,
    now: datetime | None = None,
    limiter: DomainLimiter | None = None,
) -> dict[str, FetchResult]:
    """Fetch every source that is not in backoff. A failing source never blocks the others."""
    now = now or datetime.now(UTC)
    limiter = limiter or DomainLimiter(1.0)
    results: dict[str, FetchResult] = {}
    for src in sources:
        ensure_source(session, src)
        session.commit()
        row = session.scalars(select(Source).where(Source.id == src.id)).one()
        if row.next_attempt_at and row.next_attempt_at > now:
            continue
        limiter.wait(src.feed_url)
        res = fetch_feed(src, client, FetchState(row.etag, row.last_modified))
        results[src.id] = res
        if res.status == "error":
            row.failures += 1
            row.next_attempt_at = now + _backoff(row.failures, res.retry_after)
            session.commit()
            continue
        if res.status == "ok":
            store_items(session, src, res.items)
            row.etag, row.last_modified = res.etag, res.last_modified
        row.failures = 0
        row.next_attempt_at = None
        session.commit()
    return results
