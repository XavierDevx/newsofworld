from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from now.cluster import (
    assign_pending,
    assign_story,
    embed,
    embed_pending,
    get_embedder,
    pairwise_f1,
)
from now.ingest import ensure_source
from now.models import Article, Story
from tests.helpers import make_source

T0 = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
QUAKE_A = (
    "Strong earthquake hits Chile coast, tsunami warning issued",
    "A magnitude 7.1 earthquake struck off the coast of central Chile on Tuesday and authorities issued a tsunami warning",
)
QUAKE_B = (
    "Chile earthquake: tsunami warning after magnitude 7.1 quake",
    "Authorities issued a tsunami warning after a magnitude 7.1 earthquake struck off the central coast of Chile",
)
RATES = (
    "Central bank raises interest rates by a quarter point",
    "The bank said inflation remained above target and borrowing costs would rise for mortgages",
)


def add(session: Session, n: int, text: tuple[str, str], at: datetime) -> int:
    src = make_source()
    ensure_source(session, src)
    art = Article(
        source_id=src.id,
        canonical_url=f"https://a.example/{n}",
        title=text[0],
        extract=text[1],
        published_at=at,
    )
    session.add(art)
    session.commit()
    embed_pending(session)
    return art.id


def test_embed_shape_and_unit_norm() -> None:
    vecs = embed(["hello world", "東京で強い地震が発生しました", "زلزال قوي يضرب الساحل اليوم", ""])
    assert vecs.shape == (4, 384)
    norms = np.linalg.norm(vecs[:3], axis=1)
    assert np.allclose(norms, 1.0, atol=1e-5)


def test_same_event_same_story(session: Session) -> None:
    a = add(session, 1, QUAKE_A, T0)
    b = add(session, 2, QUAKE_B, T0 + timedelta(hours=2))
    s1 = assign_story(session, a, threshold=0.5)
    s2 = assign_story(session, b, threshold=0.5)
    assert s1 == s2
    assert session.scalars(select(Story)).all().__len__() == 1


def test_unrelated_articles_new_story(session: Session) -> None:
    a = add(session, 1, QUAKE_A, T0)
    b = add(session, 2, RATES, T0 + timedelta(hours=1))
    assert assign_story(session, a, threshold=0.5) != assign_story(session, b, threshold=0.5)


def test_outside_window_starts_new_story(session: Session) -> None:
    a = add(session, 1, QUAKE_A, T0)
    b = add(session, 2, QUAKE_B, T0 + timedelta(hours=100))
    assert assign_story(session, a, threshold=0.5) != assign_story(session, b, threshold=0.5)


def test_story_primary_is_earliest_article(session: Session) -> None:
    late = add(session, 1, QUAKE_B, T0 + timedelta(hours=3))
    early = add(session, 2, QUAKE_A, T0)
    sid = assign_story(session, late, threshold=0.5)
    assert assign_story(session, early, threshold=0.5) == sid
    story = session.get(Story, sid)
    assert story is not None
    assert story.primary_article_id == early
    assert story.first_published_at == T0


def test_pairwise_f1() -> None:
    gold = {1: 1, 2: 1, 3: 2, 4: 2}
    assert pairwise_f1({1: 9, 2: 9, 3: 8, 4: 8}, gold) == 1.0
    assert pairwise_f1({1: 1, 2: 2, 3: 3, 4: 4}, gold) == 0.0


@pytest.mark.ml
def test_same_event_two_languages_same_story() -> None:
    pytest.importorskip("sentence_transformers")
    try:
        emb = get_embedder("minilm")
        vecs = emb.encode(
            [
                "Strong earthquake hits Chile coast",
                "Fuerte terremoto sacude la costa de Chile",
                "Central bank raises interest rates",
            ]
        )
    except Exception as exc:  # noqa: BLE001 - any load failure means model unavailable
        pytest.skip(f"multilingual model not available: {exc}")
    assert float(vecs[0] @ vecs[1]) > float(vecs[0] @ vecs[2])


def test_the_model_revision_can_be_pinned(monkeypatch: pytest.MonkeyPatch) -> None:
    """NOW_EMBEDDER_REVISION pins the Hugging Face commit; unset or empty means the default."""
    import sys
    import types

    seen: list[dict[str, object]] = []

    class Fake:
        def __init__(self, name: str, **kwargs: object) -> None:
            seen.append({"name": name, **kwargs})

    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = Fake  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    from now.cluster import SentenceTransformerEmbedder

    monkeypatch.setenv("NOW_EMBEDDER_REVISION", "abc123")
    SentenceTransformerEmbedder()
    monkeypatch.setenv("NOW_EMBEDDER_REVISION", "")
    SentenceTransformerEmbedder()
    assert [call["revision"] for call in seen] == ["abc123", None]


def test_assign_pending_stops_when_asked_and_leaves_the_rest_for_next_time(
    session: Session,
) -> None:
    for n in range(4):
        add(session, n, RATES, T0 + timedelta(minutes=n))
    asked = iter([False, False, True])  # two articles, then "stop"
    assert assign_pending(session, should_stop=lambda: next(asked, True)) == 2
    assigned = session.scalars(select(Article.story_id).where(Article.story_id.is_not(None))).all()
    assert len(assigned) == 2
    left = session.scalars(select(Article.id).where(Article.story_id.is_(None))).all()
    assert len(left) == 2
    assert assign_pending(session) == 2  # the next cycle takes the rest, nothing was lost
    assert session.scalars(select(Article.id).where(Article.story_id.is_(None))).all() == []
    assert len(session.scalars(select(Story)).all()) == 1  # and they joined the same story
