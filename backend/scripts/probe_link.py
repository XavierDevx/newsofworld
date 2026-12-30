"""Temporary probe: how Interferencia's feed writes its links. Prints no publisher text but slugs."""

import re
from urllib.parse import unquote, urljoin, urlsplit

import feedparser
import httpx

FEED = "https://interferencia.cl/rss.xml"
HEADERS = {"User-Agent": "NOW-measurement/1.0 (one-off research script)"}


def shape(text: str) -> str:
    """The link with any text between tags removed."""
    text = re.sub(r"(>|%3E)(?:(?!<|%3C).)*(<|%3C)", r"\1…\2", text, flags=re.IGNORECASE)
    return text[:260]


client = httpx.Client(headers=HEADERS, follow_redirects=True, timeout=30.0)
response = client.get(FEED)
print("feed", response.status_code, response.headers.get("content-type"))
for raw in re.findall(r"<link>(.*?)</link>", response.text, re.DOTALL)[:4]:
    print("raw <link>:", shape(raw.strip()))
entries = feedparser.parse(response.content).entries
broken = [e for e in entries if re.search(r"<|%3C", e.get("link", ""), re.IGNORECASE)]
print(f"entries={len(entries)} with markup in link={len(broken)}")
for e in broken[:4]:
    link, guid = e.get("link", ""), e.get("id", "")
    print("parsed link:", shape(link))
    print("parsed guid:", shape(guid))
    href = re.search(r'href="([^"]*)"', unquote(link))
    if href:
        target = urljoin(FEED, href[1])
        got = client.get(target)
        print(f"href -> {urlsplit(target).path[:90]} : HTTP {got.status_code} {got.url.path[:40]}")
