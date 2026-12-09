"""Reader mode: extract article text on demand. Never stores it (see CLAUDE.md invariants)."""

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx
import trafilatura
from protego import Protego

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

USER_AGENT = "NowReader/0.1 (portfolio project; reader mode on demand)"
ROBOTS_TOKEN = "NowReader"
MAX_BYTES = 2_000_000
MAX_ROBOTS_BYTES = 512_000  # RFC 9309: parsers must handle at least 500 KiB
MAX_REDIRECTS = 3
DEADLINE_S = 30.0
ROBOTS_TTL_S = 3600.0
ROBOTS_FAILURE_TTL_S = 60.0
ROBOTS_MAX_ORIGINS = 1000


class ReaderRefused(Exception):
    """Policy says no: link_only source, robots.txt, a non-public target, or an off-host redirect."""


class ReaderFailed(Exception):
    """Allowed, but the page could not be fetched or yielded no article text."""


@dataclass(frozen=True)
class ReaderResult:
    url: str
    title: str | None
    text: str


@dataclass
class _Page:
    status: int
    content: bytes


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _get(client: httpx.Client, url: str, max_bytes: int) -> _Page:
    """GET following redirects only within the same host (so robots.txt keeps applying),
    refusing non-public targets at every hop, reading in bounded chunks under a deadline."""
    host = urlsplit(url).netloc
    started = time.monotonic()
    for _ in range(MAX_REDIRECTS + 1):
        try:
            assert_public_url(url)
        except BlockedAddress as exc:
            raise ReaderRefused(str(exc)) from exc
        try:
            with client.stream(
                "GET",
                url,
                headers={"User-Agent": USER_AGENT, "Accept-Encoding": ACCEPT_ENCODING},
                follow_redirects=False,
            ) as resp:
                location = resp.headers.get("location")
                if resp.is_redirect and location:
                    previous = urlsplit(url).scheme
                    url = urljoin(url, location)
                    target = urlsplit(url)
                    if target.netloc != host or target.scheme not in ("http", "https"):
                        raise ReaderRefused("redirect to another host")
                    if previous == "https" and target.scheme == "http":
                        raise ReaderRefused("redirect downgrades https to http")
                    continue
                try:
                    body = read_body(
                        resp.iter_raw(),
                        resp.headers.get("content-encoding", ""),
                        max_bytes,
                        started + DEADLINE_S,
                    )
                except BodyTooLarge as exc:
                    raise ReaderFailed("page too large") from exc
                except BodyTimeout as exc:
                    raise ReaderFailed("timeout") from exc
                except BodyUndecodable as exc:
                    raise ReaderFailed("undecodable response") from exc
                return _Page(resp.status_code, body)
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise ReaderFailed(f"fetch failed: {type(exc).__name__}") from exc
    raise ReaderFailed("too many redirects")


class RobotsCache:
    """robots.txt verdicts per origin with a TTL. Rules only: page text is never cached."""

    def __init__(
        self, ttl: float = ROBOTS_TTL_S, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._ttl, self._clock = ttl, clock
        self._entries: OrderedDict[str, tuple[float, Protego | bool]] = OrderedDict()
        self._lock = threading.Lock()  # /read runs in a thread pool; the download is outside it

    def allows(self, url: str, client: httpx.Client) -> bool:
        origin = _origin(url)
        now = self._clock()
        with self._lock:
            cached = self._entries.get(origin)
        if cached is None or cached[0] <= now:
            cached = self._fetch(origin, client, now)
            with self._lock:
                self._entries[origin] = cached
                self._entries.move_to_end(origin)
                while len(self._entries) > ROBOTS_MAX_ORIGINS:  # least recently fetched out
                    self._entries.popitem(last=False)
        rules = cached[1]
        if isinstance(rules, bool):
            return rules
        return bool(rules.can_fetch(url, ROBOTS_TOKEN))

    def _fetch(self, origin: str, client: httpx.Client, now: float) -> tuple[float, Protego | bool]:
        """RFC 9309: 2xx parse (with * and $ wildcards); 4xx no rules; 5xx or failure disallow."""
        try:
            page = _get(client, f"{origin}/robots.txt", MAX_ROBOTS_BYTES)
        except (ReaderRefused, ReaderFailed):
            return now + ROBOTS_FAILURE_TTL_S, False
        if page.status >= 500:
            return now + ROBOTS_FAILURE_TTL_S, False
        if page.status >= 400:
            return now + self._ttl, True
        return now + self._ttl, Protego.parse(page.content.decode("utf-8", errors="replace"))


def _host_allowed(url: str, source: SourceEntry) -> bool:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return any(host == h or host.endswith("." + h) for h in source.reader_hosts)


def fetch_reader(
    url: str, source: SourceEntry, client: httpx.Client, robots: RobotsCache | None = None
) -> ReaderResult:
    if source.access_policy == "link_only":
        raise ReaderRefused(f"source {source.id} is link_only")
    if urlsplit(url).scheme not in ("http", "https"):
        raise ReaderRefused("only http(s) URLs")
    if not _host_allowed(url, source):
        raise ReaderRefused(f"host is not one of source {source.id}'s reader_hosts")
    if not (robots or RobotsCache()).allows(url, client):
        raise ReaderRefused("robots.txt disallows or is unavailable")
    page = _get(client, url, MAX_BYTES)
    if page.status >= 400:
        raise ReaderFailed(f"HTTP {page.status}")
    text = trafilatura.extract(page.content, url=url, include_comments=False, include_tables=False)
    if not text:
        raise ReaderFailed("no article text found")
    meta = trafilatura.extract_metadata(page.content, default_url=url)
    return ReaderResult(url=url, title=meta.title if meta else None, text=text)
