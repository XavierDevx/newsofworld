"""How long stories are kept: the more outlets covered one, the longer it stays.

A story only one outlet wrote about is the least useful thing the database holds (it can be
neither an antecedent nor a "seen by many" signal), and the database grows by thousands of articles a
day. So the keep time grows with the number of different outlets: by default 1 outlet 8 days, 2
outlets 30 days, 3 or more 90 days. Outlets, not independent origins: a story that three outlets
each wrote themselves is kept as long as one that three outlets copied from one wire. Several feeds
of one outlet (its sections) are one outlet (`sources.outlet`, Task 27).

Every deleted article leaves a tombstone (a 16-byte hash of its URL) for TOMBSTONE_DAYS, so a feed
that still lists an undated item cannot bring it back as fresh news.

The age of a story is that of its newest article, also when the stored `last_published_at` says
otherwise.
"""

import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any

from sqlalchemy import Select, case, delete, distinct, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from now.ingest import MAX_ITEM_AGE_DAYS
from now.models import Article, DeletedUrl, RawItem, Source, Story, StorySummary
from now.urls import url_hash

log = logging.getLogger("now.retention")

# (at least this many outlets, keep this many days since the last article)
Rule = tuple[int, int]
DEFAULT_RULES: tuple[Rule, ...] = ((1, MAX_ITEM_AGE_DAYS), (2, 30), (3, 90))
# Stories handled per cycle: the first cycles after switching it on have a backlog, and the
# deletion must not eat the time the cycle deadline leaves for the rest.
PRUNE_BATCH = 2000
CHUNK = 500
# An item an old story lists but that has no date comes back as news unless its URL is remembered.
# Longer than any feed keeps an item listed in practice; a short memory is what keeps this table small.
TOMBSTONE_DAYS = 30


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
    # everything past its keep time, also what a cycle's batch does not reach
    expired_stories: int = 0
    expired_articles: int = 0

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


def _expired(now: datetime, rules: tuple[Rule, ...]) -> Select[Any]:
    """The stories past their keep time, all of them. The keep time is applied in SQL, before any
    limit: stories kept 30 or 90 days are always the oldest rows, so filtering after a limit would
    let them fill the window and starve the 1-outlet stories that are the point of the rule."""
    shortest = rules[0][1]
    outlets = func.count(distinct(func.coalesce(Source.outlet, Source.id)))
    keep_days = case(
        *[(outlets >= at_least, days) for at_least, days in reversed(rules)], else_=shortest
    )
    # an article newer than the stored date keeps the story (greatest ignores a NULL)
    newest = func.greatest(Story.last_published_at, func.max(Article.published_at))
    return (
        select(Story.id)
        .join(Article, Article.story_id == Story.id, isouter=True)
        .join(Source, Source.id == Article.source_id, isouter=True)
        .where(Story.last_published_at < now - timedelta(days=shortest))
        .group_by(Story.id, Story.last_published_at)
        .having(newest < now - func.make_interval(0, 0, 0, keep_days))
    )


def _expired_stories(
    session: Session, now: datetime, rules: tuple[Rule, ...], only: list[int] | None = None
) -> list[int]:
    """The oldest PRUNE_BATCH expired stories, or those of `only` that are still expired."""
    query = _expired(now, rules).order_by(Story.last_published_at).limit(PRUNE_BATCH)
    if only is not None:
        query = query.where(Story.id.in_(only))
    return list(session.scalars(query))


def _articles_of(session: Session, story_ids: list[int] | Select[Any]) -> int:
    query = select(func.count()).select_from(Article).where(Article.story_id.in_(story_ids))
    return session.scalar(query) or 0


def _remember(session: Session, urls: list[str], now: datetime) -> None:
    for k in range(0, len(urls), 5000):
        session.execute(
            insert(DeletedUrl)
            .values([{"url_hash": url_hash(u), "deleted_at": now} for u in urls[k : k + 5000]])
            .on_conflict_do_nothing(index_elements=["url_hash"])
        )


def prune(
    session: Session,
    now: datetime,
    rules: tuple[Rule, ...] = DEFAULT_RULES,
    *,
    delete_rows: bool,
    delete_loose: bool = True,
    still_locked: Callable[[], bool] = lambda: True,
) -> PruneResult:
    """Delete (or, with delete_rows False, only count) what has outlived its keep time: the
    stories with their articles and summaries, the articles that never joined a story, and the
    raw layer older than the shortest keep time. `delete_loose` False means embedding or
    clustering did not finish this cycle: the articles without a story are waiting, not abandoned
    (Task 27), and may be the second outlet of a story, so no story is deleted either (Task 36).
    No chunk of stories is deleted once `still_locked` says the cycle lock is gone."""
    shortest = now - timedelta(days=rules[0][1])
    ids = _expired_stories(session, now, rules)
    everything = _expired(now, rules)
    result = PruneResult(stories=len(ids), articles=_articles_of(session, ids) if ids else 0)
    result.expired_stories = (
        session.scalar(select(func.count()).select_from(everything.subquery())) or 0
    )
    result.expired_articles = _articles_of(session, everything)
    loose = select(Article.id).where(Article.story_id.is_(None), Article.published_at < shortest)
    loose_count = 0
    if delete_loose:
        loose_count = session.scalar(select(func.count()).select_from(loose.subquery())) or 0
    result.articles += loose_count
    result.expired_articles += loose_count
    result.raw_items = (
        session.scalar(
            select(func.count()).select_from(RawItem).where(RawItem.fetched_at < shortest)
        )
        or 0
    )
    if not delete_rows:
        return result
    result.stories, result.articles = 0, loose_count  # from here on: what really goes
    for k in range(0, len(ids) if delete_loose else 0, CHUNK):
        if not still_locked():
            break
        chosen = ids[k : k + CHUNK]
        # lock the rows (an article cannot join a locked story) and ask again: one may have got
        # news since it was chosen
        session.execute(select(Story.id).where(Story.id.in_(chosen)).with_for_update())
        part = _expired_stories(session, now, rules, only=chosen)
        result.stories += len(part)
        result.articles += _articles_of(session, part)
        # the tombstones go in the same transaction as the deletion: both happen or neither
        _remember(
            session,
            list(session.scalars(select(Article.canonical_url).where(Article.story_id.in_(part)))),
            now,
        )
        session.execute(delete(StorySummary).where(StorySummary.story_id.in_(part)))
        session.execute(delete(Article).where(Article.story_id.in_(part)))
        session.execute(delete(Story).where(Story.id.in_(part)))
        session.commit()
    if delete_loose:
        urls = list(
            session.scalars(
                select(Article.canonical_url).where(
                    Article.story_id.is_(None), Article.published_at < shortest
                )
            )
        )
        _remember(session, urls, now)
        session.execute(
            delete(Article).where(Article.story_id.is_(None), Article.published_at < shortest)
        )
    session.execute(delete(RawItem).where(RawItem.fetched_at < shortest))
    session.execute(
        delete(DeletedUrl).where(DeletedUrl.deleted_at < now - timedelta(days=TOMBSTONE_DAYS))
    )
    session.commit()
    return result
