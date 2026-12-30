"""Temporary: per listed outlet, find its terms pages and print the sentences that matter for a
news list (RSS use, reproduction, storage, automated access). A site that refuses is recorded,
never worked around: robots.txt is honoured and one honest User-Agent is used."""

import re
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import feedparser
import httpx

from now.newsfeed import REGISTRY
from now.registry import load_registry

AGENT = "NOW-terms-review/1.0 (one-off research script)"
LINK = re.compile(
    r"terms|conditions|condiciones|t[eé]rminos|aviso[ -]?legal|legal|copyright|rss|termos|"
    r"condi[cç][oõ]es|syndicat|permissions|reprint|republi|pol[ií]tica[ -]de[ -]uso",
    re.IGNORECASE,
)
FEEDS = re.compile(r"\brss\b|\bfeeds?\b|headline|titulares|manchetes|aggregat|agregad|syndicat|sindica", re.IGNORECASE)
USE = re.compile(
    r"reproduc|redistribu|republi|non-?commercial|no comercial|personal use|uso personal|uso pessoal|"
    r"scrap|crawl|automated|automatizad|robot|store|almacen|armazen|cach[eé]|database|base de datos|"
    r"prohib|proib|without (?:the |our )?(?:prior )?(?:written )?(?:permission|consent)|sin (?:la )?autorizaci|"
    r"sem (?:a )?autoriza|creative commons|CC BY",
    re.IGNORECASE,
)


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.text: list[str] = []
        self.href: str | None = None
        self.label: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1
        if tag == "a":
            self.href, self.label = dict(attrs).get("href"), []
        if tag in ("p", "li", "h1", "h2", "h3", "br", "div"):
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip -= 1
        if tag == "a" and self.href:
            self.links.append((self.href, " ".join(self.label).strip()))
            self.href = None

    def handle_data(self, data):
        if self.skip:
            return
        self.text.append(data)
        if self.href:
            self.label.append(data.strip())


def parse(html: str) -> Page:
    page = Page()
    page.feed(html[:2_000_000])
    return page


def get(client: httpx.Client, url: str, robots: dict) -> tuple[str, str | None, str]:
    """(status, html, final url)"""
    host = urlsplit(url).netloc
    if host not in robots:
        rp = RobotFileParser()
        try:
            r = client.get(f"https://{host}/robots.txt")
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except httpx.HTTPError:
            rp.parse([])
        robots[host] = rp
    if not robots[host].can_fetch(AGENT, url):
        return "robots.txt disallows", None, url
    try:
        r = client.get(url)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        return type(exc).__name__, None, url
    return f"HTTP {r.status_code}", r.text if r.status_code == 200 else None, str(r.url)


def clip(sentence: str) -> str:
    return " ".join(sentence.split())[:320]


def review(item: tuple[int, str, list]) -> str:
    n, outlet, entries = item
    out = [f"\n=== {n} | {outlet} | feeds: {', '.join(e.id for e in entries)}"]
    robots: dict = {}
    with httpx.Client(headers={"User-Agent": AGENT}, follow_redirects=True, timeout=20.0) as client:
        site = None
        try:
            r = client.get(entries[0].feed_url)
            feed = feedparser.parse(r.content)
            rights = feed.feed.get("rights") or feed.feed.get("copyright")
            out.append(f"feed: HTTP {r.status_code}" + (f" | rights: {clip(rights)}" if rights else ""))
            links = [e.get("link", "") for e in feed.entries if str(e.get("link", "")).startswith("http")]
            if links and "%3C" not in links[0]:
                site = "https://" + urlsplit(links[0]).netloc + "/"
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
            out.append(f"feed: {type(exc).__name__}")
        site = site or "https://" + urlsplit(entries[0].feed_url).netloc + "/"
        status, html, final = get(client, site, robots)
        out.append(f"home: {final} {status}")
        if html is None:
            return "\n".join(out)
        found: dict[str, str] = {}
        for href, label in parse(html).links:
            url = urljoin(final, href).split("#")[0]
            if url.startswith("http") and LINK.search(f"{label} {urlsplit(url).path}"):
                if not re.search(r"privacy|privacidad|privacidade|cookie|\.xml$", url, re.IGNORECASE):
                    found.setdefault(url, label)
        ranked = sorted(
            found,
            key=lambda u: (
                not re.search(r"rss|syndic|feed", f"{found[u]} {u}", re.IGNORECASE),
                not re.search(r"terms|condi|t[eé]rm|termos|aviso|legal", f"{found[u]} {u}", re.IGNORECASE),
                len(u),
            ),
        )[:4]
        if not ranked:
            out.append("no terms link on the home page")
        budget = 9
        for url in ranked:
            status, html, final = get(client, url, robots)
            out.append(f"page: {final} {status}")
            if html is None:
                continue
            sentences = [
                s for line in "".join(parse(html).text).split("\n")
                for s in re.split(r"(?<=[.!?;])\s+", line) if 30 < len(s.strip()) < 1200
            ]  # fmt: skip
            hits = [s for s in sentences if FEEDS.search(s) and USE.search(s)]
            hits += [s for s in sentences if FEEDS.search(s) and s not in hits][:2]
            hits += [s for s in sentences if USE.search(s) and s not in hits][:3]
            for sentence in hits[: min(4, budget)]:
                out.append(f"  > {clip(sentence)}")
                budget -= 1
    return "\n".join(out)


def main() -> None:
    outlets: dict[str, list] = {}
    for e in load_registry(REGISTRY):
        if e.category is not None and e.news_use != "none":
            outlets.setdefault(e.outlet or e.name, []).append(e)
    work = [(n, o, es) for n, (o, es) in enumerate(sorted(outlets.items()), 1)]
    print(f"OUTLETS {len(work)}")
    with ThreadPoolExecutor(8) as pool:
        for block in pool.map(review, work):
            print(block, flush=True)
    print("\nEND")


if __name__ == "__main__":
    main()
