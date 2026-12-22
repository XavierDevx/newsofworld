"""Trend layer: independent-source counting and a documented score."""

import math
import re
from dataclasses import dataclass
from datetime import datetime

HALF_LIFE_HOURS = 12.0
VELOCITY_CAP = 5.0
DEFAULT_QUALITY = 0.7
# An agency's own registry entry is one origin with the republishers that carry its dateline.
# Without this a wire counts twice: "src:europa-press" and "agency:Europa Press" (T13-3).
OWN_AGENCY = {
    "ansa-english": "ANSA",
    "xinhua-english": "Xinhua",
    "europa-press": "Europa Press",
    "agencia-brasil": "Agência Brasil",
    "prensa-latina": "Prensa Latina",
}


@dataclass
class ArticleRow:
    id: int
    source_id: str
    title: str
    extract: str
    published_at: datetime
    agency: str | None
    syndication_key: str | None
    # the outlet's main feed when source_id is one of its sections (Task 27); None = source_id
    outlet: str | None = None

    @property
    def outlet_key(self) -> str:
        return self.outlet or self.source_id


@dataclass
class StoryStats:
    independent_sources: int
    first_published_at: datetime
    last_published_at: datetime
    quality: float = 1.0
    wire_outlets: int = 0


SIMILARITY = 0.5  # Jaccard of word 3-shingles: a rewritten lede of the same wire still matches
SHINGLE = 3
BASIS_WORDS = 60  # about the first 300 characters
MIN_SHINGLES = 5  # below this a title or stub is too short to call two texts copies
MAX_ARTICLES = 1000  # hard bound on the work per story: only the earliest N articles are compared


def _shingles(a: ArticleRow) -> frozenset[str]:
    words = re.findall(r"\w+", a.extract.lower())[:BASIS_WORDS]
    if len(" ".join(words)) < 40:  # no usable extract: fall back to the title
        words = re.findall(r"\w+", a.title.lower())
    if len(words) < SHINGLE:
        return frozenset(words)
    return frozenset(" ".join(words[i : i + SHINGLE]) for i in range(len(words) - SHINGLE + 1))


def _same_text(x: frozenset[str], y: frozenset[str]) -> bool:
    if len(x) < MIN_SHINGLES or len(y) < MIN_SHINGLES:
        return False
    return len(x & y) / len(x | y) >= SIMILARITY


def _copy_groups(articles: list[ArticleRow]) -> list[list[ArticleRow]]:
    """The articles grouped into copies of one report: the same syndication key or a
    near-identical text."""
    articles = sorted(articles, key=lambda a: (a.published_at, a.id))[:MAX_ARTICLES]
    parent = list(range(len(articles)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    shingles = [_shingles(a) for a in articles]
    # identical texts (a wire copied by dozens of outlets) merge in linear time and only one
    # of them takes part in the similarity search
    first_with: dict[frozenset[str], int] = {}
    reps: list[int] = []
    for i, sh in enumerate(shingles):
        if len(sh) >= MIN_SHINGLES and sh in first_with:
            parent[find(i)] = find(first_with[sh])
        else:
            first_with.setdefault(sh, i)
            reps.append(i)
    # Prefix filtering: two sets with Jaccard >= SIMILARITY must share a shingle among the first
    # |x| - ceil(SIMILARITY * |x|) + 1 of each (in one fixed order), so only articles sharing a
    # prefix shingle are ever compared. Same result as comparing every pair, near-linear cost.
    index: dict[str, list[int]] = {}
    for i in reps:
        sh = shingles[i]
        if len(sh) < MIN_SHINGLES:
            continue
        ordered = sorted(sh)
        prefix = ordered[: len(ordered) - math.ceil(SIMILARITY * len(ordered)) + 1]
        candidates = {j for token in prefix for j in index.get(token, ())}
        for j in candidates:
            if find(i) != find(j) and _same_text(sh, shingles[j]):
                parent[find(i)] = find(j)
        for token in prefix:
            index.setdefault(token, []).append(i)
    # copies sharing a syndication key, whatever their text
    by_key: dict[str, int] = {}
    for i, a in enumerate(articles):
        if a.syndication_key is not None:
            parent[find(i)] = find(by_key.setdefault(a.syndication_key, i))
    groups: dict[int, list[ArticleRow]] = {}
    for i, a in enumerate(articles):
        groups.setdefault(find(i), []).append(a)
    return list(groups.values())


def _origins(groups: list[list[ArticleRow]]) -> int:
    origins: set[str] = set()
    for group in groups:
        agencies = {a.agency for a in group if a.agency}
        if agencies:
            origins |= {f"agency:{x}" for x in agencies}
        elif len({a.outlet_key for a in group}) > 1:
            origins.add(f"syn:{min(a.id for a in group)}")
        else:
            origins.add(f"src:{group[0].outlet_key}")
    return len(origins)


def _wire_outlets(groups: list[list[ArticleRow]]) -> int:
    used: set[str] = set()
    for group in groups:
        agencies = {a.agency for a in group if a.agency}
        # an agency's own feed did not take its own wire from anyone
        used |= {a.outlet_key for a in group if agencies - {OWN_AGENCY.get(a.outlet_key)}}
    return len(used)


def independent_source_count(articles: list[ArticleRow]) -> int:
    """Distinct origins: a copy group is one origin per attributed agency, else one origin
    when it spans several outlets, else the outlet itself."""
    return _origins(_copy_groups(articles))


def wire_outlet_count(articles: list[ArticleRow]) -> int:
    """Outlets with at least one article that is a wire: credited to an agency, or a copy of one
    that is (Task 36). A lower bound: a credit the normalizer does not know is missed."""
    return _wire_outlets(_copy_groups(articles))


def build_stats(articles: list[ArticleRow], quality: dict[str, float]) -> StoryStats:
    groups = _copy_groups(articles)  # once for both counts
    return StoryStats(
        independent_sources=_origins(groups),
        wire_outlets=_wire_outlets(groups),
        first_published_at=min(a.published_at for a in articles),
        last_published_at=max(a.published_at for a in articles),
        quality=sum(quality.get(a.source_id, DEFAULT_QUALITY) for a in articles) / len(articles),
    )


def trend_score(story: StoryStats, now: datetime) -> float:
    """log2(1+n) * (1+velocity) * quality * 0.5^(age/12h); velocity = sources per hour, capped."""
    n = story.independent_sources
    span_h = max((story.last_published_at - story.first_published_at).total_seconds() / 3600, 1.0)
    velocity = min(n / span_h, VELOCITY_CAP) / VELOCITY_CAP
    age_h = max((now - story.last_published_at).total_seconds() / 3600, 0.0)
    return float(
        math.log2(1 + n) * (1 + velocity) * story.quality * 0.5 ** (age_h / HALF_LIFE_HOURS)
    )
