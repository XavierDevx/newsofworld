"""Candidates for the hand-labelled clustering evaluation (eval/README.md).

The newest N articles are a poor sample: most are alone, so a person labelling them finds almost
no pair about the same event and the evaluation measures nothing. The sample is built to hold
the cases the threshold decides: articles the clustering put together (several outlets, one
event), and the nearest *other* story to each of those (a near miss, where two stories might be
one). Whatever room is left is filled with the newest articles. The sample is blind: the file
does not say which story the system gave each article, so the person labelling is not steered.
"""

from datetime import datetime, timedelta

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from now.models import Article, Story

PER_STORY = 4
WINDOW_HOURS = 72


def select_candidates(session: Session, n: int, now: datetime) -> list[Article]:
    since = now - timedelta(hours=WINDOW_HOURS)
    chosen: dict[int, Article] = {}

    def add(articles: list[Article]) -> None:
        for art in articles:
            if len(chosen) < n:
                chosen.setdefault(art.id, art)

    def of_story(story_id: int) -> list[Article]:
        return list(
            session.scalars(
                select(Article)
                .where(Article.story_id == story_id)
                .order_by(Article.published_at)
                .limit(PER_STORY)
            )
        )

    multi = session.execute(
        select(Story.id, Story.centroid)
        .join(Article, Article.story_id == Story.id)
        .where(Story.last_published_at >= since, Story.centroid.is_not(None))
        .group_by(Story.id)
        .having(func.count(distinct(Article.source_id)) >= 2)
        .order_by(Story.last_published_at.desc())
        .limit(max(n // 8, 1))
    ).all()
    for story_id, centroid in multi:
        add(of_story(story_id))
        near = session.scalar(
            select(Story.id)
            .where(
                Story.id != story_id,
                Story.last_published_at >= since,
                Story.centroid.is_not(None),
            )
            .order_by(Story.centroid.cosine_distance(centroid))
            .limit(1)
        )
        if near is not None:
            add(of_story(near))
    add(
        list(
            session.scalars(
                select(Article)
                .where(Article.published_at >= since)
                .order_by(Article.published_at.desc())
                .limit(n)
            )
        )
    )
    return list(chosen.values())


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(text: str) -> str:
    """A feed title that starts with = + - or @ runs as a formula when the CSV is opened in a
    spreadsheet; a leading apostrophe makes it plain text (Task 27, SNT-11)."""
    return "'" + text if text.startswith(_FORMULA_START) else text


def csv_plain(text: str) -> str:
    """Undo `csv_safe` when the labelled file is read back."""
    return text[1:] if text.startswith("'") and text[1:].startswith(_FORMULA_START) else text
