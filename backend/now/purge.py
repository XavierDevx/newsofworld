"""Remove what was already stored from sources that left the registry (Task 28).

Taking a feed out of `sources.yaml` stops new items; it does not delete the articles, raw items
and summaries already in the database. This does, for the sources it is given. The stories those
articles belonged to keep the other outlets' articles: their count, first and last dates and
primary article are recomputed (the primary article is the earliest one, as in the clustering),
their cached summary is deleted because it may cite and quote the removed articles (the next
enrich stage writes a new one), and a story left without articles is deleted. The centroid is
left as it was: it is only used to place new articles and the next ones move it.

Retention counts outlets from the articles still stored, so a purge can shorten the time a story
is kept; the counts say how many stories the next retention run would then delete. Applying takes
the worker's lock (`purge_between_cycles`): the counts and dates read at the start would otherwise
overwrite what a running cycle adds.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, delete, distinct, func, select, text, update
from sqlalchemy.orm import Session

from now.db import CYCLE_LOCK_KEY
from now.models import Article, RawItem, Source, Story, StorySummary
from now.retention import DEFAULT_RULES, Rule, days_to_keep


@dataclass
class PurgeResult:
    articles: int = 0
    raw_items: int = 0
    stories_changed: int = 0
    stories_deleted: int = 0
    sources: int = 0
    # stories that keep other outlets' articles but, with fewer outlets, are past their keep time
    stories_newly_expired: int = 0
    unknown: list[str] = field(default_factory=list)  # ids the database has no source for


class CycleRunning(RuntimeError):
    """A worker cycle holds the lock."""


def _expired_among(
    session: Session,
    story_ids: list[int],
    without: list[str],
    now: datetime,
    rules: tuple[Rule, ...],
) -> set[int]:
    """Which of these stories retention would delete, counting only articles of other sources."""
    rows = session.execute(
        select(
            Article.story_id,
            func.count(distinct(func.coalesce(Source.outlet, Source.id))),
            func.max(Article.published_at),
        )
        .join(Source, Source.id == Article.source_id)
        .where(Article.story_id.in_(story_ids), Article.source_id.not_in(without))
        .group_by(Article.story_id)
    )
    return {
        sid
        for sid, outlets, last in rows
        if sid is not None and last < now - timedelta(days=days_to_keep(outlets, rules))
    }


def purge_between_cycles(
    engine: Engine, source_ids: list[str], rules: tuple[Rule, ...] = DEFAULT_RULES
) -> PurgeResult:
    """`purge_sources` with apply, holding the cycle lock; CycleRunning if a cycle has it. Needs a
    direct (not pooled) connection, like the worker."""
    with engine.connect() as lock:
        got = lock.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": CYCLE_LOCK_KEY}).scalar()
        lock.commit()
        if not got:
            raise CycleRunning("a worker cycle is running")
        try:
            with Session(engine) as session:
                return purge_sources(session, source_ids, apply=True, rules=rules)
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CYCLE_LOCK_KEY})
            lock.commit()


def purge_sources(
    session: Session,
    source_ids: list[str],
    *,
    apply: bool,
    now: datetime | None = None,
    rules: tuple[Rule, ...] = DEFAULT_RULES,
) -> PurgeResult:
    """Count (apply False) or delete everything stored from `source_ids`. One transaction."""
    ids = sorted(set(source_ids))
    result = PurgeResult()
    if not ids:
        return result
    article_ids = select(Article.id).where(Article.source_id.in_(ids))
    result.articles = session.scalar(select(func.count()).select_from(article_ids.subquery())) or 0
    result.raw_items = (
        session.scalar(select(func.count()).select_from(RawItem).where(RawItem.source_id.in_(ids)))
        or 0
    )
    found = set(session.scalars(select(Source.id).where(Source.id.in_(ids))))
    result.sources = len(found)
    result.unknown = [i for i in ids if i not in found]
    touched = list(
        session.scalars(
            select(Article.story_id)
            .where(Article.source_id.in_(ids), Article.story_id.is_not(None))
            .distinct()
        )
    )
    survivors = (
        {
            sid: (n, first, last)
            for sid, n, first, last in session.execute(
                select(
                    Article.story_id,
                    func.count(),
                    func.min(Article.published_at),
                    func.max(Article.published_at),
                )
                .where(Article.story_id.in_(touched), Article.source_id.not_in(ids))
                .group_by(Article.story_id)
            )
        }
        if touched
        else {}
    )
    result.stories_deleted = sum(1 for s in touched if s not in survivors)
    result.stories_changed = len(touched) - result.stories_deleted
    if survivors:
        at, kept = (
            now or datetime.now(UTC),
            [s for s in touched if s is not None and s in survivors],
        )
        already = _expired_among(session, kept, [], at, rules)
        result.stories_newly_expired = len(_expired_among(session, kept, ids, at, rules) - already)
    if not apply:
        return result
    try:
        if touched:
            session.execute(delete(StorySummary).where(StorySummary.story_id.in_(touched)))
        # the articles go first: nothing else points at them except the story's primary id
        session.execute(delete(Article).where(Article.source_id.in_(ids)))
        for story_id, (count, first, last) in survivors.items():
            primary = session.scalar(
                select(Article.id)
                .where(Article.story_id == story_id)
                .order_by(Article.published_at, Article.id)
                .limit(1)
            )
            session.execute(
                update(Story)
                .where(Story.id == story_id)
                .values(
                    article_count=count,
                    first_published_at=first,
                    last_published_at=last,
                    primary_article_id=primary,
                )
            )
        gone = [s for s in touched if s not in survivors]
        if gone:
            session.execute(delete(Story).where(Story.id.in_(gone)))
        session.execute(delete(RawItem).where(RawItem.source_id.in_(ids)))
        session.execute(delete(Source).where(Source.id.in_(ids)))
        session.commit()
    except Exception:
        session.rollback()
        raise
    return result
