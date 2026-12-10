"""Feed ingestion: conditional fetch, resilience, idempotent storage by canonical URL."""

import html
import logging
import math
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import urljoin, urlsplit

import feedparser
import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from now.models import Article, RawItem, Source
from now.netguard import (
    ACCEPT_ENCODING,
    BlockedAddress,
    BodyTimeout,
    BodyTooLarge,
    BodyUndecodable,
    assert_public_url,
    read_body,
)
from now.registry import SourceEntry
from now.urls import canonicalize_url

EXTRACT_MAX = 300
EXTRACT_SCAN_MAX = 20_000
TITLE_MAX = 300
GUID_MAX = 500
MAX_FEED_BYTES = 5_000_000
FEED_DEADLINE_S = 60.0
# One cycle spends at most this long fetching: 82 hosts that all hang would take 82 minutes at
# FEED_DEADLINE_S each, past the 45-minute job limit. The sources left over wait for the next cycle.
INGEST_BUDGET_S = 20 * 60.0
INGEST_PROGRESS_EVERY = 25
MAX_URL_BYTES = 2000
MAX_ITEM_AGE_DAYS = 30
MAX_REDIRECTS = 5
log = logging.getLogger("now.ingest")
BACKOFF_BASE_S = 300
BACKOFF_MAX_S = 6 * 3600
USER_AGENT = "NOW-NewsOfWorld/0.1 (+https://github.com/XavierDevx; noncommercial reader)"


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


def _parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Seconds, or an HTTP date (RFC 9110 allows both; a date in the past means 0).
    Anything else, a negative number or a non-finite one is ignored."""
    if not value:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = parsedate_to_datetime(value)
        except (TypeError, ValueError, IndexError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        return max((when - (now or datetime.now(UTC))).total_seconds(), 0.0)
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


class FeedTooLarge(Exception):
    """Decoded body above MAX_FEED_BYTES (also stops gzip bombs)."""


class FeedTimeout(Exception):
    """Total time for one source above FEED_DEADLINE_S (httpx timeouts are per read)."""


class FeedUndecodable(Exception):
    """Unsupported or corrupt Content-Encoding."""


@dataclass
class Fetched:
    status_code: int
    headers: httpx.Headers
    content: bytes


def _get_guarded(client: httpx.Client, url: str, headers: dict[str, str]) -> Fetched:
    """GET that re-checks every hop (redirects are followed by hand so none can reach a
    non-public address) and reads the body in bounded chunks under a total deadline."""
    started = time.monotonic()
    for _ in range(MAX_REDIRECTS + 1):
        assert_public_url(url)
        with client.stream(
            "GET", url, headers=headers, timeout=20.0, follow_redirects=False
        ) as resp:
            location = resp.headers.get("location")
            if resp.is_redirect and location:
                previous, url = urlsplit(url).scheme, urljoin(url, location)
                if previous == "https" and urlsplit(url).scheme == "http":
                    raise BlockedAddress("redirect downgrades https to http")
                continue
            try:
                body = read_body(
                    resp.iter_raw(),
                    resp.headers.get("content-encoding", ""),
                    MAX_FEED_BYTES,
                    started + FEED_DEADLINE_S,
                )
            except BodyTooLarge as exc:
                raise FeedTooLarge from exc
            except BodyTimeout as exc:
                raise FeedTimeout from exc
            except BodyUndecodable as exc:
                raise FeedUndecodable from exc
            return Fetched(resp.status_code, resp.headers, body)
    raise BlockedAddress("too many redirects")


def fetch_feed(source: SourceEntry, client: httpx.Client, state: FetchState | None) -> FetchResult:
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": ACCEPT_ENCODING}
    if state and state.etag:
        headers["If-None-Match"] = state.etag
    if state and state.last_modified:
        headers["If-Modified-Since"] = state.last_modified
    try:
        resp = _get_guarded(client, source.feed_url, headers)
    except BlockedAddress as exc:
        return FetchResult("error", error=f"blocked: {exc}")
    except FeedTooLarge:
        return FetchResult("error", error=f"response too large (> {MAX_FEED_BYTES} bytes)")
    except FeedTimeout:
        return FetchResult("error", error=f"timeout after {FEED_DEADLINE_S:.0f}s")
    except FeedUndecodable:
        return FetchResult("error", error="response body could not be decoded")
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        # type and host only: the message and the query string can carry tokens
        host = urlsplit(source.feed_url).hostname
        return FetchResult("error", error=f"{type(exc).__name__} fetching {host}")
    if resp.status_code == 304:
        return FetchResult("not_modified", etag=state.etag if state else None)
    if resp.status_code >= 400:
        return FetchResult(
            "error",
            error=f"HTTP {resp.status_code}",
            retry_after=_parse_retry_after(resp.headers.get("Retry-After")),
        )
    if re.search(rb"<!ENTITY", resp.content, re.IGNORECASE):
        return FetchResult("error", error="feed declares XML entities (rejected)")
    parsed = feedparser.parse(resp.content)
    if parsed.bozo and not parsed.entries:
        return FetchResult("error", error=f"malformed feed: {type(parsed.bozo_exception).__name__}")
    items = []
    for e in parsed.entries:
        url = e.get("link")
        if not url:
            continue
        pp = e.get("published_parsed") or e.get("updated_parsed")
        try:
            published = (
                datetime(pp[0], pp[1], pp[2], pp[3], pp[4], pp[5], tzinfo=UTC) if pp else None
            )
        except (ValueError, OverflowError):
            published = None
        items.append(
            FeedItem(
                guid=_clean(str(e.get("id") or url))[:GUID_MAX],
                url=url,
                title=_clean((e.get("title") or "").strip())[:TITLE_MAX],
                published_at=published,
                summary=_clean(e.get("summary", ""))[:EXTRACT_SCAN_MAX],
            )
        )
    return FetchResult(
        "ok",
        items=items,
        etag=resp.headers.get("ETag"),
        last_modified=resp.headers.get("Last-Modified"),
    )


def _extract(summary: str) -> str:
    """Plain-text extract. Linear time: bounded input and a tag pattern that cannot rescan
    an unclosed '<' (the old [^>]+ was quadratic)."""
    text = html.unescape(re.sub(r"<[^<>]*>", " ", summary[:EXTRACT_SCAN_MAX]))
    return re.sub(r"\s+", " ", text).strip()[:EXTRACT_MAX]


def _clean(text: str) -> str:
    return text.replace("\x00", "")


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


def _canonical_or_none(url: str) -> str | None:
    """Canonical URL, or None for anything a feed must not be able to store: not http(s),
    no host, malformed, or too long for the unique index."""
    url = url.strip()
    if not url or len(url) > 4 * MAX_URL_BYTES:
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return None
        canonical = canonicalize_url(url)
    except ValueError:
        return None
    return canonical if len(canonical.encode()) <= MAX_URL_BYTES else None


def _effective_date(published_at: datetime | None, now: datetime) -> datetime | None:
    """Undated or future-dated (feed bug) items take the fetch time; items older than
    MAX_ITEM_AGE_DAYS are not news and are skipped (None)."""
    if published_at is None or published_at > now + timedelta(days=1):
        return now
    if published_at < now - timedelta(days=MAX_ITEM_AGE_DAYS):
        return None
    return published_at


def store_items(
    session: Session, source: SourceEntry, items: list[FeedItem], now: datetime | None = None
) -> int:
    """Insert new articles idempotently (unique canonical_url). Returns rows created.
    Items with an unusable URL or an ancient date are skipped, never fatal."""
    ensure_source(session, source)
    now = now or datetime.now(UTC)
    created = 0
    for it in items:
        canonical = _canonical_or_none(it.url)
        published = _effective_date(it.published_at, now)
        if canonical is None or published is None:
            continue
        title = _clean(it.title)[:TITLE_MAX]
        guid = _clean(it.guid)[:GUID_MAX]
        try:
            with session.begin_nested():  # one bad item must not roll back the others
                stmt = (
                    insert(Article)
                    .values(
                        source_id=source.id,
                        canonical_url=canonical,
                        title=title,
                        published_at=published,
                        extract=_extract(_clean(it.summary)),
                    )
                    .on_conflict_do_nothing(index_elements=["canonical_url"])
                    .returning(Article.id)
                )
                if session.execute(stmt).scalar_one_or_none() is None:
                    continue
                session.add(
                    RawItem(
                        source_id=source.id,
                        guid=guid,
                        payload={
                            "guid": guid,
                            "url": it.url[:MAX_URL_BYTES],
                            "title": title,
                            "published_at": it.published_at.isoformat()
                            if it.published_at
                            else None,
                        },
                    )
                )
        except Exception as exc:  # noqa: BLE001 - containment boundary: skip the item, keep going
            log.warning("item skipped for %s: %s", source.id, type(exc).__name__)
            continue
        created += 1
    session.commit()
    return created


def _backoff(failures: int, retry_after: float | None) -> timedelta:
    delay = min(BACKOFF_BASE_S * 2 ** min(failures - 1, 30), BACKOFF_MAX_S)
    return timedelta(seconds=min(max(delay, retry_after or 0), BACKOFF_MAX_S))


def _ingest_one(
    session: Session,
    src: SourceEntry,
    client: httpx.Client,
    now: datetime,
    limiter: DomainLimiter,
    results: dict[str, FetchResult],
) -> None:
    ensure_source(session, src)
    session.commit()
    row = session.scalars(select(Source).where(Source.id == src.id)).one()
    if row.next_attempt_at and row.next_attempt_at > now:
        return
    limiter.wait(src.feed_url)
    res = fetch_feed(src, client, FetchState(row.etag, row.last_modified))
    results[src.id] = res
    if res.status == "error":
        row.failures += 1
        row.next_attempt_at = now + _backoff(row.failures, res.retry_after)
        session.commit()
        return
    if res.status == "ok":
        store_items(session, src, res.items, now=now)
        row.etag, row.last_modified = res.etag, res.last_modified
    row.failures = 0
    row.next_attempt_at = None
    session.commit()


def ingest_sources(
    session: Session,
    sources: list[SourceEntry],
    client: httpx.Client,
    now: datetime | None = None,
    limiter: DomainLimiter | None = None,
    budget_s: float = INGEST_BUDGET_S,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, FetchResult]:
    """Fetch every source that is not in backoff. Whatever one source does (even an error we
    did not foresee) is contained: it is recorded, backed off, and the others carry on. When the
    time budget is spent the remaining sources are skipped (not failed, not backed off)."""
    now = now or datetime.now(UTC)
    limiter = limiter or DomainLimiter(1.0)
    results: dict[str, FetchResult] = {}
    started = clock()
    for done, src in enumerate(sources):
        if done and done % INGEST_PROGRESS_EVERY == 0:
            log.info("ingest: %d of %d sources, %.0f s", done, len(sources), clock() - started)
        if clock() - started > budget_s:
            log.warning(
                "ingest budget spent: %d of %d sources skipped", len(sources) - done, len(sources)
            )
            break
        try:
            _ingest_one(session, src, client, now, limiter, results)
        except Exception as exc:  # noqa: BLE001 - containment boundary: one source must not stop the cycle
            session.rollback()
            log.warning("source %s failed: %s", src.id, type(exc).__name__)
            # type only: the message may carry URLs, tokens or feed content
            results[src.id] = FetchResult("error", error=f"unexpected {type(exc).__name__}")
            row = session.get(Source, src.id)
            if row is not None:
                row.failures += 1
                row.next_attempt_at = now + _backoff(row.failures, None)
                session.commit()
    return results
