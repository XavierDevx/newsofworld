"""Remove what was already stored from sources that left the registry (Task 28).

Taking a feed out of `sources.yaml` stops new items; it does not delete the articles, raw items
and summaries already in the database. This does, for the sources it is given. The stories those
articles belonged to keep the other outlets' articles: their count, first and last dates and
primary article are recomputed (the primary article is the earliest one, as in the clustering),
their cached summary is deleted because it may cite and quote the removed articles (the next
enrich stage writes a new one), and a story left without articles is deleted. The centroid is
left as it was: it is only used to place new articles and the next ones move it.
"""

from dataclasses import dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from now.models import Article, RawItem, Source, Story, StorySummary


@dataclass
class PurgeResult:
    articles: int = 0
    raw_items: int = 0
    stories_changed: int = 0
    stories_deleted: int = 0
    sources: int = 0


def purge_sources(session: Session, source_ids: list[str], *, apply: bool) -> PurgeResult:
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
    result.sources = (
        session.scalar(select(func.count()).select_from(Source).where(Source.id.in_(ids))) or 0
    )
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
