"""Reader mode: extract article text on demand. Never stores it (see CLAUDE.md invariants)."""

from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
import trafilatura

from now.netguard import BlockedAddress, assert_public_url
from now.registry import SourceEntry

USER_AGENT = "NowReader/0.1 (portfolio project; reader mode on demand)"
ROBOTS_TOKEN = "NowReader"
MAX_BYTES = 2_000_000
MAX_REDIRECTS = 3


class ReaderRefused(Exception):
    """Policy says no: link_only source, robots.txt, or an off-host redirect."""


class ReaderFailed(Exception):
    """Allowed, but the page could not be fetched or yielded no article text."""


@dataclass(frozen=True)
class ReaderResult:
    url: str
    title: str | None
    text: str


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _get(client: httpx.Client, url: str) -> httpx.Response:
    """GET following redirects only within the same host (so robots.txt keeps applying)."""
    host = urlsplit(url).netloc
    for _ in range(MAX_REDIRECTS + 1):
        try:
            assert_public_url(url)
        except BlockedAddress as exc:
            raise ReaderRefused(str(exc)) from exc
        resp = client.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=False)
        if not resp.is_redirect:
            return resp
        url = urljoin(url, resp.headers.get("location", ""))
        if urlsplit(url).netloc != host or urlsplit(url).scheme not in ("http", "https"):
            raise ReaderRefused("redirect to another host")
    raise ReaderFailed("too many redirects")


def _robots_allows(url: str, client: httpx.Client) -> bool:
    """RFC 9309: 2xx parse; 4xx no rules (allow); 5xx or network error means disallow."""
    try:
        resp = _get(client, f"{_origin(url)}/robots.txt")
    except httpx.HTTPError:
        return False
    if resp.status_code >= 500:
        return False
    if resp.status_code >= 400:
        return True
    parser = RobotFileParser()
    parser.parse(resp.text.splitlines())
    return parser.can_fetch(ROBOTS_TOKEN, url)


def fetch_reader(url: str, source: SourceEntry, client: httpx.Client) -> ReaderResult:
    if source.access_policy == "link_only":
        raise ReaderRefused(f"source {source.id} is link_only")
    if urlsplit(url).scheme not in ("http", "https"):
        raise ReaderRefused("only http(s) URLs")
    if not _robots_allows(url, client):
        raise ReaderRefused("robots.txt disallows or is unavailable")
    try:
        resp = _get(client, url)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise ReaderFailed(f"fetch failed: {exc}") from exc
    if len(resp.content) > MAX_BYTES:
        raise ReaderFailed("page too large")
    text = trafilatura.extract(resp.text, url=url, include_comments=False, include_tables=False)
    if not text:
        raise ReaderFailed("no article text found")
    meta = trafilatura.extract_metadata(resp.text, default_url=url)
    return ReaderResult(url=url, title=meta.title if meta else None, text=text)
