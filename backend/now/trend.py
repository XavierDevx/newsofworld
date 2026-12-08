"""Trend layer: independent-source counting and a documented score."""

import math
from dataclasses import dataclass
from datetime import datetime

HALF_LIFE_HOURS = 12.0
VELOCITY_CAP = 5.0
DEFAULT_QUALITY = 0.7


@dataclass
class ArticleRow:
    id: int
    source_id: str
    title: str
    extract: str
    published_at: datetime
    agency: str | None
    syndication_key: str | None


@dataclass
class StoryStats:
    independent_sources: int
    first_published_at: datetime
    last_published_at: datetime
    quality: float = 1.0


def independent_source_count(articles: list[ArticleRow]) -> int:
    """Distinct origins: one per attributed agency, one per shared syndication key,
    otherwise one per outlet."""
    key_counts: dict[str, int] = {}
    for a in articles:
        if a.syndication_key:
            key_counts[a.syndication_key] = key_counts.get(a.syndication_key, 0) + 1
    origins: set[str] = set()
    for a in articles:
        if a.agency:
            origins.add(f"agency:{a.agency}")
        elif a.syndication_key and key_counts[a.syndication_key] > 1:
            origins.add(f"syn:{a.syndication_key}")
        else:
            origins.add(f"src:{a.source_id}")
    return len(origins)


def build_stats(articles: list[ArticleRow], quality: dict[str, float]) -> StoryStats:
    return StoryStats(
        independent_sources=independent_source_count(articles),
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
