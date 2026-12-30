"""Which groups of today's news are covered enough for a timeline draft (design 2026-12-30).

It reads nothing and stores nothing: it takes the items the feeds hold and returns groups."""

import datetime as dt
from collections import Counter
from dataclasses import dataclass

from now.cluster import Embedder, group_vectors
from now.newsfeed import Item
from now.normalize import agency_of, syndication_key
from now.registry import SourceEntry, outlet_of
from now.trend import OWN_AGENCY, ArticleRow, independent_source_count

SECTIONS = frozenset({"mundo", "chile", "tecnologia", "salud", "economia"})
MIN_OUTLETS = 3
MIN_OUTLETS_CHILE = 2  # Chilean affairs show up in few of the feeds


@dataclass(frozen=True)
class Group:
    items: tuple[Item, ...]  # oldest first
    outlets: int  # distinct origins: a wire republished counts once
    category: str

    @property
    def date(self) -> dt.date:
        return self.items[0].published.date()


# their terms bar text mining or AI use (docs/reviews/feed-terms-review.md): nothing of theirs may
# reach a model, so the drafts do not read them
NO_MODEL = frozenset({"the-diplomat"})


def readable(registry: list[SourceEntry]) -> list[SourceEntry]:
    """The feeds that may be read, as copies that keep the extract: it is read in memory to group
    them and is never written."""
    return [
        e.model_copy(update={"news_use": "extract"})
        for e in registry
        if e.news_use != "none" and e.id not in NO_MODEL
    ]


def qualifying(items: list[Item], registry: list[SourceEntry], embedder: Embedder) -> list[Group]:
    """The groups that qualify, most outlets first, then most items."""
    entries = {e.id: e for e in registry}
    rows = sorted({i.url: i for i in items}.values(), key=lambda i: (i.published, i.url))
    if not rows:
        return []
    vectors = embedder.encode([f"{i.title}. {i.extract}" for i in rows])
    members: dict[int, list[Item]] = {}
    for item, k in zip(rows, group_vectors([i.published for i in rows], vectors), strict=True):
        members.setdefault(k, []).append(item)

    found = []
    for group in members.values():
        category = Counter(i.category for i in group).most_common(1)[0][0]
        outlets = independent_source_count(
            [
                ArticleRow(
                    n,
                    i.source,
                    i.title,
                    i.extract,
                    i.published,
                    agency_of(i.title, i.extract) or OWN_AGENCY.get(i.source),
                    syndication_key(i.title, i.extract),
                    outlet_of(entries[i.source]),
                )
                for n, i in enumerate(group)
            ]
        )
        least = MIN_OUTLETS_CHILE if category == "chile" else MIN_OUTLETS
        if category in SECTIONS and outlets >= least:
            found.append(Group(tuple(group), outlets, category))
    return sorted(found, key=lambda g: (-g.outlets, -len(g.items), g.items[0].url))
