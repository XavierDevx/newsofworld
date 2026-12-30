"""Spike, not product: how many stories covered by several outlets have a Wikipedia article?

Reads the feeds, groups the items with the clustering of the first NOW, and searches Wikipedia for
each group. The log is public: it prints counts, article links and Wikipedia titles, never a title
or an extract of a publisher.
"""

import re
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import numpy as np

from now.cluster import _Index, _place, get_embedder
from now.newsfeed import REGISTRY, Item, fetch_all
from now.normalize import agency_of, syndication_key
from now.registry import load_registry, outlet_of
from now.trend import OWN_AGENCY, ArticleRow, independent_source_count

SHOWN = 80
AGENT = "NOW-measurement/1.0 (one-off research script)"
STOP = set(
    """
the a an of in on at to for and or but with from by as is are was were be has have had will after
over new says said how why what who its his her their this that not no más el la los las un una unos
unas de del en y o que con por para al se su sus es son fue como tras sobre ante entre hasta desde
pero ya lo le les este esta estos estas
""".split()  # noqa: SIM905
)


@dataclass
class Art:
    id: int
    published_at: datetime
    embedding: Any


def terms(titles: list[str]) -> list[str]:
    """The words the titles of a group share, proper names first."""
    seen: Counter[str] = Counter()
    proper: set[str] = set()
    for title in titles:
        words = [w for w in re.findall(r"[^\W\d_][\w'’-]+", title) if w.lower() not in STOP]
        seen.update({w.lower() for w in words})
        proper |= {w.lower() for w in words[1:] if w[0].isupper()}
    ranked = sorted(seen, key=lambda w: (-(seen[w] + (w in proper)), -len(w), w))
    return ranked[:4]


def ask(client: httpx.Client, lang: str, query: str) -> list[dict[str, Any]] | None:
    params: dict[str, str | int] = {
        "action": "query", "format": "json", "formatversion": 2, "generator": "search",
        "gsrsearch": query, "gsrlimit": 5, "prop": "extracts", "exintro": 1, "explaintext": 1,
        "exlimit": "max",
    }  # fmt: skip
    for wait in (5.0, 30.0, 0.0):
        time.sleep(0.5)
        try:
            r = client.get(f"https://{lang}.wikipedia.org/w/api.php", params=params, timeout=30.0)
            if r.status_code == 200:
                return sorted(r.json().get("query", {}).get("pages", []), key=lambda p: p["index"])
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(wait)
    return None


def main() -> None:
    registry = [e.model_copy(update={"news_use": "extract"}) for e in load_registry(REGISTRY)]
    entries = {e.id: e for e in registry}
    now = datetime.now(UTC)
    items, failed = fetch_all(registry, httpx.Client(), now)
    items = sorted({i.url: i for i in items}.values(), key=lambda i: (i.published, i.url))
    print(f"{len(items)} items, {len(failed)} feeds failed")
    ages = Counter(min((now - i.published).days, 7) for i in items)
    print("age in days -> items:", dict(sorted(ages.items())))

    embedder = get_embedder("minilm")
    vectors = embedder.encode([f"{i.title}. {i.extract}" for i in items])
    index = _Index(len(items) + 1)
    groups: dict[int, list[tuple[Item, np.ndarray]]] = {}
    for n, (item, vec) in enumerate(zip(items, vectors, strict=True)):
        k = _place(index, Art(n, item.published, vec), 0.78, timedelta(hours=72))
        groups.setdefault(k, []).append((item, vec))

    def distinct(k: int) -> int:
        rows = []
        for n, (i, _) in enumerate(groups[k]):
            entry = entries[i.source]
            rows.append(ArticleRow(
                n, i.source, i.title, i.extract, i.published,
                agency_of(i.title, i.extract) or OWN_AGENCY.get(i.source),
                syndication_key(i.title, i.extract), outlet_of(entry),
            ))  # fmt: skip
        return independent_source_count(rows)

    counts = {k: distinct(k) for k in groups}
    category = {
        k: Counter(i.category for i, _ in g).most_common(1)[0][0] for k, g in groups.items()
    }
    print(f"{len(groups)} groups")
    for at_least in (2, 3, 5):
        by = Counter(category[k] for k in groups if counts[k] >= at_least)
        total = sum(by.values())
        print(f"groups with >= {at_least} distinct sources: {total} {dict(by.most_common())}")

    ranked = sorted(groups, key=lambda k: (-counts[k], -len(groups[k])))
    chosen = [k for k in ranked if counts[k] >= 3][:SHOWN]
    chosen += [k for k in ranked if counts[k] == 2 and category[k] == "chile"][:10]
    print(f"searching Wikipedia for {len(chosen)} groups", flush=True)
    wiki = httpx.Client(headers={"User-Agent": AGENT})
    for number, k in enumerate(chosen, 1):
        members = groups[k]
        centroid = index.units[k]
        print(f"\n#{number} {category[k]} sources={counts[k]} items={len(members)} "
              f"languages={dict(Counter(i.language for i, _ in members))}")  # fmt: skip
        for i, _ in sorted(members, key=lambda m: -float(m[1] @ centroid))[:2]:
            print(f"  link {i.url}")
        for lang in ("es", "en"):
            titles = [i.title for i, _ in members if i.language == lang]
            words = terms(titles or [i.title for i, _ in members])
            pages: list[dict[str, Any]] | None = []
            used = 0
            for size in (4, 3, 2):
                if len(words) < 2:
                    break
                used = min(size, len(words))
                pages = ask(wiki, lang, " ".join(words[:size]))
                if pages is None or pages:
                    break
            if pages is None:
                print(f"  {lang}: search failed")
                continue
            if not pages:
                print(f"  {lang}: no article")
                continue
            texts = [f"{p['title']}. {p.get('extract', '')[:600]}" for p in pages]
            scores = embedder.encode(texts) @ centroid
            for score, page in sorted(zip(scores, pages, strict=True), key=lambda s: -s[0])[:3]:
                print(f"  {lang} {score:.2f} ({used} terms) {page['title']}", flush=True)


if __name__ == "__main__":
    main()
