"""Topic of a story and the Chile contest (Task 13). Uses the offline hashing embedder, so these
tests prove the mechanism (which class wins, the minimum, what is stored), not the accuracy of the
real model."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy.orm import Session

from now import topics
from now.cluster import embed
from now.models import Story


def _centroid(text: str) -> np.ndarray:
    return np.asarray(embed([text]), dtype=np.float32)


def _one(text: str) -> topics.Result:
    (result,) = topics.classify(_centroid(text))
    return result


def test_every_class_has_the_same_number_of_descriptions() -> None:
    """A class with more descriptions wins more often just by having more chances."""
    assert {len(d) for d in topics._DESCRIPTIONS.values()} == {4}
    assert len(topics._CHILE) == len(topics._ABROAD) == 4


def test_a_description_is_classified_as_its_own_topic() -> None:
    """The nearest description to a text equal to one of them is that class, in both languages."""
    for topic in topics.TOPICS:
        for description in topics._DESCRIPTIONS[topic]:
            result = _one(description)
            assert result.topic == topic and result.score > 0.99


def test_a_non_topic_class_gives_no_topic() -> None:
    """Politics, war, crime, weather or lifestyle win their own description: no topic. (Sport and
    science have their own classes too, but are listed under a section: see the next test.)"""
    for cls in set(topics._DESCRIPTIONS) - set(topics.TOPICS) - set(topics._SECTION_OF):
        for description in topics._DESCRIPTIONS[cls]:
            result = _one(description)
            assert result.topic is None and result.score > 0.99, cls


def test_science_is_listed_under_health_and_stays_its_own_class() -> None:
    """Task 22: a science story is in the Health section ("Health & Science"), and the two classes
    still compete separately, so a health description is not taken by science or the other way round."""
    assert "science" in topics._DESCRIPTIONS and "science" not in topics.TOPICS
    assert topics._SECTION_OF == {"science": "health"}
    for description in topics._DESCRIPTIONS["science"]:
        result = _one(description)
        assert result.topic == "health" and result.score > 0.99
    for description in topics._DESCRIPTIONS["health"]:
        assert _one(description).topic == "health"
    # and under the minimum it is still no topic at all
    text = topics._DESCRIPTIONS["science"][0] + " plus a few unrelated words zzz qqq"
    result = _one(text)
    assert result.topic == "health"
    original = topics.MIN_SCORE
    try:
        topics.MIN_SCORE = result.score + 0.01
        assert _one(text).topic is None
    finally:
        topics.MIN_SCORE = original


def test_the_minimum_is_the_boundary_between_a_topic_and_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same story is a topic just under its score and has none just over it."""
    text = topics._DESCRIPTIONS["tech"][0] + " plus a few unrelated words zzz qqq"
    result = _one(text)
    assert result.topic == "tech" and 0.25 < result.score < 0.99
    monkeypatch.setattr(topics, "MIN_SCORE", result.score - 0.01)
    assert _one(text).topic == "tech"
    monkeypatch.setattr(topics, "MIN_SCORE", result.score + 0.01)
    assert _one(text).topic is None


def test_the_chile_contest_compares_chile_with_abroad_and_has_no_threshold() -> None:
    for description in topics._CHILE:
        assert _one(description).chile is True
    for description in topics._ABROAD:
        assert _one(description).chile is False
    # a topic and Chile are independent: a business story can read as Chilean or foreign
    assert _one(topics._DESCRIPTIONS["business"][0]).topic == "business"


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


def test_classify_recent_sets_topic_score_and_chile_and_is_idempotent(session: Session) -> None:
    biz = _story(session, topics._DESCRIPTIONS["business"][1], age_h=2)
    pol = _story(session, topics._DESCRIPTIONS["politics"][0], age_h=2)
    cl = _story(session, topics._CHILE[1], age_h=2)
    week_old = _story(session, topics._DESCRIPTIONS["health"][0], age_h=150)  # inside 7 days
    old = _story(session, topics._DESCRIPTIONS["health"][0], age_h=200)  # outside
    assert topics.classify_recent(session) == 4
    for story in (biz, pol, cl, week_old, old):
        session.refresh(story)
    assert (biz.topic, pol.topic, week_old.topic, old.topic) == ("business", None, "health", None)
    assert biz.topic_score is not None and biz.topic_score > 0.99
    assert cl.chile is True and biz.chile is not None
    assert old.topic_score is None and old.chile is None
    assert topics.classify_recent(session) == 4  # again: same result
    session.refresh(biz)
    assert biz.topic == "business"


def test_classify_recent_follows_a_moved_centroid(session: Session) -> None:
    """The centroid moves as articles join: the next cycle re-decides."""
    story = _story(session, topics._DESCRIPTIONS["tech"][0], age_h=1)
    topics.classify_recent(session)
    session.refresh(story)
    assert story.topic == "tech"
    story.centroid = _centroid(topics._DESCRIPTIONS["politics"][0])[0]
    session.commit()
    topics.classify_recent(session)
    session.refresh(story)
    assert story.topic is None


def test_no_recent_stories_is_a_no_op(session: Session) -> None:
    assert topics.classify_recent(session) == 0


# ------------------------------------------------ Task 29: classify what changed, not the week


def test_classify_recent_with_only_leaves_the_other_stories_alone(session: Session) -> None:
    from sqlalchemy import select

    touched = _story(session, topics._DESCRIPTIONS["tech"][0], age_h=1)
    calm = _story(session, topics._DESCRIPTIONS["health"][0], age_h=1)
    topics.classify_recent(session)  # everything classified once
    session.refresh(calm)
    assert calm.topic == "health"
    calm.centroid = _centroid(topics._DESCRIPTIONS["politics"][0])[0]  # moved, but not "touched"
    touched_centroid = _centroid(topics._DESCRIPTIONS["business"][1])[0]
    session.commit()
    assert topics.classify_recent(session, only={touched.id: touched_centroid}) == 1
    session.expire_all()
    assert session.scalar(select(Story.topic).where(Story.id == touched.id)) == "business"
    assert session.scalar(select(Story.topic).where(Story.id == calm.id)) == "health"  # not re-read


def test_classify_recent_with_only_also_takes_the_stories_never_classified(
    session: Session,
) -> None:
    """A story whose first classification was missed (stage skipped, crash) is not lost."""
    fresh = _story(session, topics._DESCRIPTIONS["tech"][0], age_h=2)  # topic_score is NULL
    assert topics.classify_recent(session, only={}) == 1
    session.refresh(fresh)
    assert fresh.topic == "tech" and fresh.topic_score is not None
    assert topics.classify_recent(session, only={}) == 0  # now it has a score: nothing to do


def test_classify_recent_with_only_does_not_read_the_centroid_of_classified_stories(
    session: Session, engine: object
) -> None:
    from sqlalchemy import event

    for text in ("tech", "health", "business"):
        _story(session, topics._DESCRIPTIONS[text][0], age_h=1)
    topics.classify_recent(session)
    fetched = 0

    def count(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal fetched
        if "stories.centroid" in statement and statement.lstrip().upper().startswith("SELECT"):
            fetched += cursor.rowcount

    event.listen(engine, "after_cursor_execute", count)  # type: ignore[arg-type]
    try:
        assert topics.classify_recent(session, only={}) == 0
    finally:
        event.remove(engine, "after_cursor_execute", count)  # type: ignore[arg-type]
    assert fetched == 0


def test_classify_recent_with_only_does_not_download_what_it_already_has(
    session: Session, engine: object
) -> None:
    """Opus review of Task 29: the stories of `only` are new, so their score is NULL, and the
    fallback query used to download their centroid again."""
    from sqlalchemy import event

    fresh = [_story(session, topics._DESCRIPTIONS[k][0], age_h=1) for k in ("tech", "health")]
    only = {
        s.id: _centroid(topics._DESCRIPTIONS[k][0])[0] for s, k in zip(fresh, ("tech", "health"))
    }
    fetched = 0

    def count(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal fetched
        if "stories.centroid" in statement and statement.lstrip().upper().startswith("SELECT"):
            fetched += max(cursor.rowcount, 0)

    event.listen(engine, "after_cursor_execute", count)  # type: ignore[arg-type]
    try:
        assert topics.classify_recent(session, only=only) == 2
    finally:
        event.remove(engine, "after_cursor_execute", count)  # type: ignore[arg-type]
    assert fetched == 0
    session.expire_all()
    assert [s.topic for s in fresh] == ["tech", "health"]


def test_a_story_deleted_meanwhile_does_not_fail_the_stage(session: Session) -> None:
    """The purge script deletes stories without the cycle lock."""
    kept = _story(session, topics._DESCRIPTIONS["tech"][0], age_h=1)
    only = {kept.id: _centroid(topics._DESCRIPTIONS["tech"][0])[0], 987654: _centroid("x")[0]}
    assert topics.classify_recent(session, only=only) == 2
    session.refresh(kept)
    assert kept.topic == "tech"
