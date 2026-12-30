"""Temporary: find and test feeds that fill the gaps of a personal reading list.

The log is public: it prints addresses and counts, never a title or a text.
"""

import re
import time
from urllib.parse import urljoin, urlsplit

import feedparser
import httpx
from protego import Protego

AGENT = "NOW-measurement/1.0 (one-off research script)"
SITES = {
    "Chile": [
        "https://www.biobiochile.cl/",
        "https://www.elmostrador.cl/",
        "https://www.t13.cl/",
        "https://www.24horas.cl/",
        "https://www.emol.com/",
        "https://www.eldesconcierto.cl/",
        "https://www.pauta.cl/",
        "https://www.cienciaenchile.cl/",
        "https://www.tarreo.com/",
        "https://www.fayerwayer.com/",
    ],
    "Latam": [
        "https://www.xataka.com.mx/",
        "https://www.enter.co/",
        "https://canaltech.com.br/",
        "https://agencia.fapesp.br/",
        "https://www.scidev.net/america-latina/",
        "https://agenciadenoticias.unal.edu.co/",
        "https://www.cinepremiere.com.mx/",
        "https://www.omelete.com.br/",
        "https://www.levelup.com/",
    ],
}
GUESSES = ("/feed/", "/feed", "/rss", "/rss.xml", "/feed.xml", "/arc/outboundfeeds/rss/")


def allowed(client: httpx.Client, url: str, cache: dict[str, Protego | bool]) -> bool:
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(url))
    if origin not in cache:
        try:
            r = client.get(origin + "/robots.txt")
            if r.status_code >= 500:
                cache[origin] = False
            else:
                cache[origin] = Protego.parse(r.text) if r.status_code < 400 else True
        except httpx.HTTPError:
            cache[origin] = False
    rules = cache[origin]
    return rules if isinstance(rules, bool) else bool(rules.can_fetch(url, "NOW-measurement"))


def get(client: httpx.Client, url: str, cache: dict[str, Protego | bool]) -> httpx.Response | str:
    if not allowed(client, url, cache):
        return "robots"
    time.sleep(1.0)
    try:
        return client.get(url)
    except httpx.HTTPError as exc:
        return type(exc).__name__


def measure(r: httpx.Response) -> str | None:
    feed = feedparser.parse(r.content[:5_000_000])
    if not feed.entries:
        return None
    lengths, ages = [], []
    for e in feed.entries:
        body = e["content"][0].get("value", "") if e.get("content") else e.get("summary", "")
        lengths.append(len(re.sub(r"<[^<>]*>", "", body)))
        when = e.get("published_parsed") or e.get("updated_parsed")
        if when:
            ages.append((time.time() - time.mktime(when)) / 86400)
    newest = f"{min(ages):.1f}" if ages else "?"
    median = sorted(lengths)[len(lengths) // 2]
    return f"items={len(feed.entries)} newest_days={newest} median_chars={median}"


def main() -> None:
    cache: dict[str, Protego | bool] = {}
    client = httpx.Client(headers={"User-Agent": AGENT}, timeout=25.0, follow_redirects=True)
    for region, sites in SITES.items():
        for site in sites:
            print(f"\n{region} {site}", flush=True)
            home = get(client, site, cache)
            found: list[str] = []
            if isinstance(home, str):
                print(f"  home: {home}")
            else:
                print(f"  home: {home.status_code}")
                for tag in re.findall(r"<link\b[^>]*>", home.text):
                    href = re.search(r"href=[\"']([^\"']+)", tag)
                    if re.search(r"application/(rss|atom)\+xml", tag) and href:
                        found.append(urljoin(str(home.url), href[1]))
            guesses = [urljoin(site, path) for path in GUESSES]
            if urlsplit(site).path != "/":
                guesses.append(site + "feed/")
            good = 0
            for url in list(dict.fromkeys(found[:4] + guesses)):
                r = get(client, url, cache)
                status = r if isinstance(r, str) else str(r.status_code)
                result = None if isinstance(r, str) or r.status_code != 200 else measure(r)
                if result:
                    how = "declared" if url in found else "guessed"
                    print(f"  OK {how} {url} -> {r.url} {result}", flush=True)
                    good += 1
                    if good == 2:
                        break
                elif url in found:
                    print(f"  no {url} ({status})", flush=True)
            if not good:
                print("  nothing")


if __name__ == "__main__":
    main()
