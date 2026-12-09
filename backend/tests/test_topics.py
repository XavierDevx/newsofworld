"""Topic of a story (Task 13). Uses the offline hashing embedder, so these tests prove the
mechanism (which class wins, the minimum, what is stored), not the accuracy of the real model."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy.orm import Session

from now import topics
from now.cluster import embed
from now.models import Story


def _centroid(text: str) -> np.ndarray:
    return np.asarray(embed([text]), dtype=np.float32)


def test_a_description_is_classified_as_its_own_topic() -> None:
    """The nearest description to a text equal to one of them is that class, in both languages."""
    for topic in topics.TOPICS:
        for description in topics._DESCRIPTIONS[topic]:
            ((got, score),) = topics.classify(_centroid(description))
            assert got == topic and score > 0.99


def test_a_non_topic_class_gives_no_topic() -> None:
    """Politics, war or sport win their own description and the story keeps no topic."""
    for cls in ("politics", "conflict", "crime", "sport", "weather", "society"):
        description = topics._DESCRIPTIONS[cls][0]
        ((got, score),) = topics.classify(_centroid(description))
        assert got is None and score > 0.99


def test_the_minimum_is_the_boundary_between_a_topic_and_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same story is a topic just under its score and has none just over it."""
    text = topics._DESCRIPTIONS["tech"][0] + " plus a few unrelated words zzz qqq"
    ((got, score),) = topics.classify(_centroid(text))
    assert got == "tech" and 0.25 < score < 0.99
    monkeypatch.setattr(topics, "MIN_SCORE", score - 0.01)
    assert topics.classify(_centroid(text))[0][0] == "tech"
    monkeypatch.setattr(topics, "MIN_SCORE", score + 0.01)
    assert topics.classify(_centroid(text))[0][0] is None


def test_empty_input_is_empty() -> None:
    assert topics.classify(np.zeros((0, 384), dtype=np.float32)) == []


def _story(session: Session, text: str, *, age_h: float) -> Story:
    story = Story(
        centroid=_centroid(text)[0],
        article_count=1,
        last_published_at=datetime.now(UTC) - timedelta(hours=age_h),
    )
    session.add(story)
    session.commit()
    return story


def test_classify_recent_sets_topic_and_score_and_is_idempotent(session: Session) -> None:
    biz = _story(session, topics._DESCRIPTIONS["business"][1], age_h=2)
    pol = _story(session, topics._DESCRIPTIONS["politics"][0], age_h=2)
    old = _story(session, topics._DESCRIPTIONS["health"][0], age_h=200)  # outside the window
    assert topics.classify_recent(session) == 2
    session.refresh(biz), session.refresh(pol), session.refresh(old)
    assert (biz.topic, pol.topic, old.topic) == ("business", None, None)
    assert biz.topic_score is not None and biz.topic_score > 0.99
    assert old.topic_score is None
    assert topics.classify_recent(session) == 2  # again: same result
    session.refresh(biz)
    assert biz.topic == "business"


def test_classify_recent_follows_a_moved_centroid(session: Session) -> None:
    """The centroid moves as articles join: the next cycle re-decides."""
    story = _story(session, topics._DESCRIPTIONS["tech"][0], age_h=1)
    topics.classify_recent(session)
    session.refresh(story)
    assert story.topic == "tech"
    story.centroid = _centroid(topics._DESCRIPTIONS["sport"][0])[0]
    session.commit()
    topics.classify_recent(session)
    session.refresh(story)
    assert story.topic is None


def test_no_recent_stories_is_a_no_op(session: Session) -> None:
    assert topics.classify_recent(session) == 0
