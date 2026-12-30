"""Feed ingestion: conditional fetch, resilience, idempotent storage by canonical URL."""

import html
import logging
import math
import re
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import unquote, urljoin, urlsplit

import feedparser
import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from now.models import Article, DeletedUrl, RawItem, Source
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
from now.urls import canonicalize_url, url_hash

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
# Feeds fetched at the same time. The network wait dominates a fetch, and the per-domain limiter
# still spaces requests to one host, so more threads only overlap different hosts.
INGEST_WORKERS = 8
# Articles per INSERT statement: 5 columns each stays far below the 65535-parameter limit.
STORE_CHUNK = 500
MAX_URL_BYTES = 2000
# The oldest view is the week (7 days); a day of margin covers a late-published item. Older items
# are never shown, so storing, embedding and clustering them is wasted work.
MAX_ITEM_AGE_DAYS = 8
MAX_REDIRECTS = 5
# A fetch still running this long after it started is abandoned (httpx timeouts are per read, so
# a server that trickles its headers could otherwise hold the whole ingest stage), and how often
# the loop looks for one.
HARD_FETCH_S = FEED_DEADLINE_S + 45.0
POLL_S = 1.0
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
    """Enforces a minimum interval between requests to the same domain. Safe to call from several
    threads: each caller reserves the next free slot for its domain under a lock and sleeps outside
    it, so callers for one host queue up one interval apart and other hosts are not held back."""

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
        self._lock = threading.Lock()
        self._host_locks: dict[str, threading.Lock] = {}
        self._finished: dict[str, float] = {}

    def wait(self, url: str) -> None:
        domain = urlsplit(url).hostname or ""
        with self._lock:
            now = self._clock()
            last = self._last.get(domain)
            slot = now if last is None else max(now, last + self.min_interval)
            self._last[domain] = slot
        if slot > now:
            self._sleep(slot - now)

    @contextmanager
    def slot(self, url: str) -> Iterator[None]:
        """One request at a time to a host, the interval counted from the end of the previous one
        (Task 27: `wait` only spaced the starts, so several feeds of one host overlapped)."""
        domain = urlsplit(url).hostname or ""
        with self._lock:
            host_lock = self._host_locks.setdefault(domain, threading.Lock())
        with host_lock:
            finished = self._finished.get(domain)
            if finished is not None:
                pause = finished + self.min_interval - self._clock()
                if pause > 0:
                    self._sleep(pause)
            try:
                yield
            finally:
                self._finished[domain] = self._clock()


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
        url = _unwrap_anchor(e.get("link") or "")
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
                title=_title(e.get("title") or ""),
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


# some feeds (Interferencia) put a whole `<a href="...">title</a>` where a URL or a title goes
_ANCHOR = re.compile(r"\s*<a\s", re.IGNORECASE)
_HREF = re.compile(r"""(?<![\w-])href\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)


def _unwrap_anchor(link: str) -> str:
    """The link, or the href when the link is an anchor percent-encoded onto the site's address;
    "" when the anchor has no address of its own on that host."""
    try:
        parts = urlsplit(link)
        path = unquote(parts.path)
        if not _ANCHOR.match(path.lstrip("/")):
            return link
        found = _HREF.search(path)
        href = html.unescape(found[1] or found[2] or "").strip() if found else ""
        if not href or href.startswith(("#", "?")):
            return ""
        # against the site's root: a relative href is not relative to the broken address around it
        target = urljoin(f"{parts.scheme}://{parts.netloc}/", href)
        return target if urlsplit(target).netloc == parts.netloc else ""
    except ValueError:
        return link  # malformed: _canonical_or_none refuses it


def _title(text: str) -> str:
    text = _clean(text.strip())
    return (_extract(text) if _ANCHOR.match(text) else text)[:TITLE_MAX]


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
        "outlet": source.outlet,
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


# how far ahead a feed's date may be and still be believed (clocks drift): a later one would sit on
# top of "Latest" and keep the story asking for a new summary
FUTURE_SLACK = timedelta(minutes=10)


def _effective_date(published_at: datetime | None, now: datetime) -> datetime | None:
    """Undated items, and items dated more than FUTURE_SLACK ahead (feed bug), take the fetch time; items older than
    MAX_ITEM_AGE_DAYS are not news and are skipped (None)."""
    if published_at is None or published_at > now + FUTURE_SLACK:
        return now
    if published_at < now - timedelta(days=MAX_ITEM_AGE_DAYS):
        return None
    return published_at


def _article_values(
    source: SourceEntry, canonical: str, it: FeedItem, published: datetime
) -> dict[str, object]:
    return {
        "source_id": source.id,
        "canonical_url": canonical,
        "title": _clean(it.title)[:TITLE_MAX],
        "published_at": published,
        "extract": _extract(_clean(it.summary)),
    }


def _raw_values(source: SourceEntry, it: FeedItem) -> dict[str, object]:
    guid = _clean(it.guid)[:GUID_MAX]
    return {
        "source_id": source.id,
        "guid": guid,
        "payload": {
            "guid": guid,
            "url": it.url[:MAX_URL_BYTES],
            "title": _clean(it.title)[:TITLE_MAX],
            "published_at": it.published_at.isoformat() if it.published_at else None,
        },
    }


def _insert_chunk(
    session: Session, source: SourceEntry, chunk: list[tuple[str, FeedItem, datetime]]
) -> int:
    """One INSERT for the articles and one for the raw items of the ones that were new.
    ON CONFLICT DO NOTHING also absorbs a URL another writer holds uncommitted (it waits for it)."""
    stmt = (
        insert(Article)
        .values([_article_values(source, c, it, pub) for c, it, pub in chunk])
        .on_conflict_do_nothing(index_elements=["canonical_url"])
        .returning(Article.canonical_url)
    )
    new = set(session.execute(stmt).scalars())
    raw = [_raw_values(source, it) for c, it, _ in chunk if c in new]
    if raw:
        session.execute(insert(RawItem).values(raw))
    return len(new)


def _insert_one(
    session: Session, source: SourceEntry, canonical: str, it: FeedItem, published: datetime
) -> bool:
    """The item-by-item path: a savepoint per item, so one bad item rolls back only itself."""
    try:
        with session.begin_nested():
            stmt = (
                insert(Article)
                .values(**_article_values(source, canonical, it, published))
                .on_conflict_do_nothing(index_elements=["canonical_url"])
                .returning(Article.id)
            )
            if session.execute(stmt).scalar_one_or_none() is None:
                return False
            session.execute(insert(RawItem).values(**_raw_values(source, it)))
    except Exception as exc:  # noqa: BLE001 - containment boundary: skip the item, keep going
        log.warning("item skipped for %s: %s", source.id, type(exc).__name__)
        return False
    return True


def _without_tombstones(
    session: Session, ordered: list[tuple[str, FeedItem, datetime]]
) -> list[tuple[str, FeedItem, datetime]]:
    """Drop the items whose URL retention deleted before: an undated item takes the fetch time as
    its date, so without this it would come back as today's news after every deletion."""
    if not ordered:
        return ordered
    dead: set[bytes] = set()
    for k in range(0, len(ordered), STORE_CHUNK):
        hashes = [url_hash(c) for c, _, _ in ordered[k : k + STORE_CHUNK]]
        dead |= set(
            session.scalars(select(DeletedUrl.url_hash).where(DeletedUrl.url_hash.in_(hashes)))
        )
    return [row for row in ordered if url_hash(row[0]) not in dead] if dead else ordered


def store_items(
    session: Session, source: SourceEntry, items: list[FeedItem], now: datetime | None = None
) -> int:
    """Insert new articles idempotently (unique canonical_url). Returns rows created.
    Items with an unusable URL or an ancient date are skipped, never fatal.

    The usual path is one statement per STORE_CHUNK items (a round trip to a remote database costs
    far more than the insert). If a statement fails, that chunk is redone item by item so the one
    item that cannot be stored is skipped and the others are kept."""
    ensure_source(session, source)
    now = now or datetime.now(UTC)
    unique: dict[str, tuple[FeedItem, datetime]] = {}
    for it in items:
        canonical = _canonical_or_none(it.url)
        published = _effective_date(it.published_at, now)
        if canonical is None or published is None:
            continue
        unique.setdefault(canonical, (it, published))  # the first item for a URL wins
    # sorted by URL: every writer takes its row locks in the same order, so two writers that share
    # URLs wait for each other instead of deadlocking
    ordered = [(c, it, pub) for c, (it, pub) in sorted(unique.items())]
    ordered = _without_tombstones(session, ordered)
    created = 0
    for k in range(0, len(ordered), STORE_CHUNK):
        chunk = ordered[k : k + STORE_CHUNK]
        try:
            with session.begin_nested():
                created += _insert_chunk(session, source, chunk)
        except Exception as exc:  # noqa: BLE001 - containment boundary: fall back to item by item
            log.warning(
                "batch insert failed for %s (%s): storing item by item",
                source.id,
                type(exc).__name__,
            )
            created += sum(_insert_one(session, source, c, it, pub) for c, it, pub in chunk)
    session.commit()
    return created


def _backoff(failures: int, retry_after: float | None) -> timedelta:
    delay = min(BACKOFF_BASE_S * 2 ** min(failures - 1, 30), BACKOFF_MAX_S)
    return timedelta(seconds=min(max(delay, retry_after or 0), BACKOFF_MAX_S))


def _prepare(session: Session, src: SourceEntry, now: datetime) -> FetchState | None:
    """Register the source and read its conditional-request state; None while it is in backoff."""
    ensure_source(session, src)
    session.commit()
    row = session.scalars(select(Source).where(Source.id == src.id)).one()
    if row.next_attempt_at and row.next_attempt_at > now:
        return None
    return FetchState(row.etag, row.last_modified)


def _fetch(
    src: SourceEntry, client: httpx.Client, state: FetchState, limiter: DomainLimiter
) -> FetchResult:
    """Runs in a worker thread: network only, never the database session."""
    try:
        with limiter.slot(src.feed_url):
            return fetch_feed(src, client, state)
    except Exception as exc:  # noqa: BLE001 - containment boundary: one source must not stop the cycle
        # type only: the message may carry URLs, tokens or feed content
        return FetchResult("error", error=f"unexpected {type(exc).__name__}")


def _record(
    session: Session,
    src: SourceEntry,
    res: FetchResult,
    now: datetime,
    results: dict[str, FetchResult],
) -> None:
    row = session.scalars(select(Source).where(Source.id == src.id)).one()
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


def _contain(
    session: Session,
    src: SourceEntry,
    exc: Exception,
    now: datetime,
    results: dict[str, FetchResult],
) -> None:
    session.rollback()
    log.warning("source %s failed: %s", src.id, type(exc).__name__)
    # type only: the message may carry URLs, tokens or feed content
    results[src.id] = FetchResult("error", error=f"unexpected {type(exc).__name__}")
    row = session.get(Source, src.id)
    if row is not None:
        row.failures += 1
        row.next_attempt_at = now + _backoff(row.failures, None)
        session.commit()


def ingest_sources(
    session: Session,
    sources: list[SourceEntry],
    client: httpx.Client,
    now: datetime | None = None,
    limiter: DomainLimiter | None = None,
    budget_s: float = INGEST_BUDGET_S,
    clock: Callable[[], float] = time.monotonic,
    workers: int = INGEST_WORKERS,
) -> dict[str, FetchResult]:
    """Fetch every source that is not in backoff, `workers` at a time. Whatever one source does
    (even an error we did not foresee) is contained: it is recorded, backed off, and the others
    carry on. When the time budget is spent the remaining sources are not started (not failed,
    not backed off). Only this thread touches the database session; the worker threads do the
    network wait."""
    now = now or datetime.now(UTC)
    limiter = limiter or DomainLimiter(1.0)
    results: dict[str, FetchResult] = {}
    started = clock()
    todo = enumerate(sources)
    flying: dict[Future[FetchResult], SourceEntry] = {}

    def start_next(pool: ThreadPoolExecutor) -> bool:
        """Start the next source that is due; False when there is none or the budget is spent."""
        for done, src in todo:
            if done and done % INGEST_PROGRESS_EVERY == 0:
                log.info("ingest: %d of %d sources, %.0f s", done, len(sources), clock() - started)
            if clock() - started > budget_s:
                log.warning(
                    "ingest budget spent: %d of %d sources skipped",
                    len(sources) - done,
                    len(sources),
                )
                return False
            try:
                state = _prepare(session, src, now)
            except Exception as exc:  # noqa: BLE001 - containment boundary
                _contain(session, src, exc, now, results)
                continue
            if state is not None:
                flying[pool.submit(_fetch, src, client, state, limiter)] = src
                return True
        return False

    pool = ThreadPoolExecutor(max_workers=max(1, workers))
    started_at: dict[Future[FetchResult], float] = {}
    abandoned = False
    try:
        more = True
        while True:
            while more and len(flying) < max(1, workers):
                before = set(flying)
                more = start_next(pool)
                for fut in set(flying) - before:
                    started_at[fut] = time.monotonic()
            if not flying:
                break
            finished, _ = wait(flying, timeout=POLL_S, return_when=FIRST_COMPLETED)
            for fut in finished:
                src = flying.pop(fut)
                started_at.pop(fut, None)
                try:
                    _record(session, src, fut.result(), now, results)
                except Exception as exc:  # noqa: BLE001 - containment boundary
                    _contain(session, src, exc, now, results)
            # a fetch that never answers must not hold the stage: give it up and back it off
            for fut in [f for f in flying if time.monotonic() - started_at[f] > HARD_FETCH_S]:
                src = flying.pop(fut)
                started_at.pop(fut, None)
                fut.cancel()
                abandoned = True
                log.warning("source %s abandoned after %.0f s", src.id, HARD_FETCH_S)
                _contain(session, src, TimeoutError(), now, results)
    finally:
        # waiting would hand the hung thread the whole cycle
        pool.shutdown(wait=not abandoned, cancel_futures=True)
    return results
