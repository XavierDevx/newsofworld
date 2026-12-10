"""How long stories are kept: the more outlets covered one, the longer it stays.

A story only one outlet wrote about is the least useful thing the database holds (it can be
neither an antecedent nor a "seen by many" signal), and the database grows by thousands of articles a
day. So the keep time grows with the number of different outlets: by default 1 outlet 8 days, 2
outlets 30 days, 3 or more 90 days. Outlets, not independent origins: a story that three outlets
each wrote themselves is kept as long as one that three outlets copied from one wire.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise

from sqlalchemy import delete, distinct, func, select
from sqlalchemy.orm import Session

from now.ingest import MAX_ITEM_AGE_DAYS
from now.models import Article, RawItem, Story, StorySummary

log = logging.getLogger("now.retention")

# (at least this many outlets, keep this many days since the last article)
Rule = tuple[int, int]
DEFAULT_RULES: tuple[Rule, ...] = ((1, MAX_ITEM_AGE_DAYS), (2, 30), (3, 90))
# Stories handled per cycle: the first cycles after switching it on have a backlog, and the
# deletion must not eat the time the cycle deadline leaves for the rest.
PRUNE_BATCH = 2000
CHUNK = 500


def parse_rules(text: str) -> tuple[Rule, ...]:
    """ "1:8,2:30,3:90" = at least 1 outlet 8 days, at least 2 outlets 30 days, ... Outlets must
    start at 1 and go up, days must not go down (more outlets never means keeping it less), and
    the shortest keep time cannot be below the age at which ingestion already drops an item,
    otherwise a deleted article could be fetched again."""
    try:
        rules = tuple(
            (int(a), int(b)) for a, b in (part.strip().split(":") for part in text.split(","))
        )
    except ValueError as exc:
        raise ValueError(f"retention rules must look like '1:8,2:30,3:90', got {text!r}") from exc
    if not rules or rules[0][0] != 1:
        raise ValueError("retention rules must start with 1 outlet")
    for (a, d), (a2, d2) in pairwise(rules):
        if a2 <= a or d2 < d:
            raise ValueError("retention rules: outlets must go up and days must not go down")
    if rules[0][1] < MAX_ITEM_AGE_DAYS:
        raise ValueError(
            f"retention rules: the first keep time cannot be below {MAX_ITEM_AGE_DAYS} days "
            "(items older than that are not ingested; a shorter keep time would fetch them again)"
        )
    return rules


def days_to_keep(outlets: int, rules: tuple[Rule, ...]) -> int:
    kept = rules[0][1]
    for at_least, days in rules:
        if outlets >= at_least:
            kept = days
    return kept


@dataclass
class PruneResult:
    stories: int = 0
    articles: int = 0
    raw_items: int = 0

    def as_dict(self) -> dict[str, int]:
        return {"stories": self.stories, "articles": self.articles, "raw_items": self.raw_items}


def _expired_stories(session: Session, now: datetime, rules: tuple[Rule, ...]) -> list[int]:
    shortest = rules[0][1]
    rows = session.execute(
        select(Story.id, Story.last_published_at, func.count(distinct(Article.source_id)))
        .join(Article, Article.story_id == Story.id, isouter=True)
        .where(Story.last_published_at < now - timedelta(days=shortest))
        .group_by(Story.id)
        .order_by(Story.last_published_at)
        .limit(PRUNE_BATCH * 4)  # most of the old ones fall under the longest rules and stay
    )
    out = [
        sid
        for sid, last, outlets in rows
        if last is not None and last < now - timedelta(days=days_to_keep(max(outlets, 1), rules))
    ]
    return out[:PRUNE_BATCH]


def prune(
    session: Session, now: datetime, rules: tuple[Rule, ...] = DEFAULT_RULES, *, delete_rows: bool
) -> PruneResult:
    """Delete (or, with delete_rows False, only count) what has outlived its keep time: the
    stories with their articles and summaries, the articles that never joined a story, and the
    raw layer older than the shortest keep time."""
    shortest = now - timedelta(days=rules[0][1])
    ids = _expired_stories(session, now, rules)
    result = PruneResult(stories=len(ids))
    result.articles = (
        session.scalar(select(func.count()).select_from(Article).where(Article.story_id.in_(ids)))
        if ids
        else 0
    ) or 0
    loose = select(Article.id).where(Article.story_id.is_(None), Article.published_at < shortest)
    result.articles += session.scalar(select(func.count()).select_from(loose.subquery())) or 0
    result.raw_items = (
        session.scalar(
            select(func.count()).select_from(RawItem).where(RawItem.fetched_at < shortest)
        )
        or 0
    )
    if not delete_rows:
        return result
    for k in range(0, len(ids), CHUNK):
        part = ids[k : k + CHUNK]
        session.execute(delete(StorySummary).where(StorySummary.story_id.in_(part)))
        session.execute(delete(Article).where(Article.story_id.in_(part)))
        session.execute(delete(Story).where(Story.id.in_(part)))
        session.commit()
    session.execute(
        delete(Article).where(Article.story_id.is_(None), Article.published_at < shortest)
    )
    session.execute(delete(RawItem).where(RawItem.fetched_at < shortest))
    session.commit()
    return result
