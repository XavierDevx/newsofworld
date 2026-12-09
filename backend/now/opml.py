"""OPML import: flat list of public http(s) feeds. XML is parsed with defusedxml."""

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException


@dataclass(frozen=True)
class OpmlFeed:
    title: str
    feed_url: str
    html_url: str | None = None


def _is_public_http(url: str) -> bool:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme not in ("http", "https") or not host:
        return False
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return ip.is_global
    try:  # legacy numeric forms the system resolver accepts: 2130706433, 0x7f.1, 127.1, 0177.0.0.1
        return ipaddress.ip_address(socket.inet_aton(host)).is_global
    except OSError:
        return True  # a name; resolution is checked by the worker at fetch time (netguard)


def parse_opml(xml: bytes) -> list[OpmlFeed]:
    try:
        root = ElementTree.fromstring(xml)
    except (ElementTree.ParseError, DefusedXmlException) as exc:
        raise ValueError(f"invalid OPML: {exc}") from exc
    feeds: list[OpmlFeed] = []
    for node in root.iter("outline"):
        url = (node.get("xmlUrl") or "").strip()
        if not url or not _is_public_http(url):
            continue
        title = (node.get("title") or node.get("text") or urlsplit(url).hostname or url).strip()
        feeds.append(OpmlFeed(title, url, (node.get("htmlUrl") or "").strip() or None))
    return feeds
