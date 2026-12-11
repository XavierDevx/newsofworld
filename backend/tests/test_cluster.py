import re
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import Engine, delete, select, update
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


# ------------------------------------------------ in-memory clustering equals one-by-one assignment


def _synthetic_corpus(session: Session, seed: int, size: int = 160) -> None:
    """Articles around a dozen "events" with varied noise, spread over six days so that the
    +-72 h window, near-threshold similarities and merges into old stories all come up."""
    rng = np.random.default_rng(seed)
    ensure_source(session, make_source())
    centers = rng.normal(size=(12, 384))
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    for n in range(size):
        noise = rng.normal(size=384)
        noise *= rng.uniform(0.15, 1.1) / np.linalg.norm(noise)
        vec = centers[rng.integers(12)] + noise
        session.add(
            Article(
                source_id="src-a",
                canonical_url=f"https://a.example/{n}",
                title=f"article {n}",
                extract="",
                published_at=T0 + timedelta(minutes=int(rng.integers(0, 6 * 24 * 60))),
                embedding=(vec / np.linalg.norm(vec)).astype(np.float32),
            )
        )
    session.commit()


def _snapshot(session: Session) -> dict[frozenset[int], tuple[object, ...]]:
    members: dict[int, set[int]] = {}
    for art in session.scalars(select(Article)):
        assert art.story_id is not None
        members.setdefault(art.story_id, set()).add(art.id)
    out: dict[frozenset[int], tuple[object, ...]] = {}
    for story in session.scalars(select(Story)):
        out[frozenset(members[story.id])] = (
            story.article_count,
            story.first_published_at,
            story.last_published_at,
            story.primary_article_id,
            np.round(np.asarray(story.centroid, dtype=np.float32), 4).tobytes(),
        )
    return out


def _reset(session: Session) -> None:
    session.execute(update(Article).values(story_id=None))
    session.execute(delete(Story))
    session.commit()


@pytest.mark.parametrize("chunk", [7, 500])
def test_assign_pending_gives_the_stories_that_one_by_one_assignment_gives(
    session: Session, monkeypatch: pytest.MonkeyPatch, chunk: int
) -> None:
    """The optimisation must not change what the clustering decides. The reference is the
    per-article rule (`assign_story`); the batch run is cut in two cycles (and in small chunks)
    so that stories written earlier are loaded again and merged into."""
    monkeypatch.setattr("now.cluster.CLUSTER_CHUNK", chunk)
    _synthetic_corpus(session, seed=11)
    order = session.scalars(select(Article.id).order_by(Article.published_at, Article.id)).all()
    for article_id in order:
        assign_story(session, article_id)
    expected = _snapshot(session)
    assert 5 < len(expected) < 100 and any(v[0] != 1 for v in expected.values())  # not trivial

    _reset(session)
    calls = iter(range(70))
    assert assign_pending(session, should_stop=lambda: next(calls, None) is None) == 70
    assert assign_pending(session) == len(order) - 70
    assert _snapshot(session) == expected


def _unit_article(session: Session, n: int, at: datetime) -> int:
    ensure_source(session, make_source())
    vec = np.zeros(384, dtype=np.float32)
    vec[0] = 1.0  # every article says the same thing: only the dates can keep them apart
    art = Article(
        source_id="src-a",
        canonical_url=f"https://a.example/w{n}",
        title=f"same {n}",
        extract="",
        published_at=at,
        embedding=vec,
    )
    session.add(art)
    session.commit()
    return art.id


def test_the_same_event_after_a_gap_of_more_than_72_hours_is_a_new_story(session: Session) -> None:
    ids = [
        _unit_article(session, 0, T0),
        _unit_article(session, 1, T0 + timedelta(hours=70)),  # within 72 h of the last: joins
        _unit_article(session, 2, T0 + timedelta(hours=70 + 73)),  # 73 h after the last: new
    ]
    assert assign_pending(session) == 3
    stories = [session.get(Article, i).story_id for i in ids]  # type: ignore[union-attr]
    assert stories[0] == stories[1] != stories[2]


def test_an_old_article_arriving_late_does_not_join_a_story_from_days_later(
    session: Session,
) -> None:
    """The window looks 72 h back and 72 h ahead: stories already stored from a later cycle count
    only if they are within it."""
    late = _unit_article(session, 0, T0 + timedelta(days=5))
    assert assign_pending(session) == 1
    near = _unit_article(session, 1, T0 + timedelta(days=5) - timedelta(hours=71))
    far = _unit_article(session, 2, T0 + timedelta(days=5) - timedelta(hours=73))
    assert assign_pending(session) == 2
    story = lambda i: session.get(Article, i).story_id  # type: ignore[union-attr]
    assert story(near) == story(late) != story(far)


def test_no_statement_binds_one_parameter_per_pending_article(
    session: Session, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OPUS-5: a bind parameter per pending id exceeds PostgreSQL's 65,535-parameter limit after a
    long backlog and clustering would fail every cycle. The ids are read with no parameters and
    the work goes in chunks, so no statement carries more parameters than a chunk."""
    from sqlalchemy import event

    monkeypatch.setattr("now.cluster.CLUSTER_CHUNK", 2)
    widest = 0

    def record(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal widest
        if not executemany and isinstance(parameters, (tuple, list, dict)):
            widest = max(widest, len(parameters))

    ensure_source(session, make_source())
    for k in range(9):
        session.add(
            Article(
                source_id="src-a",
                canonical_url=f"https://a.example/{k}",
                title=f"t{k}",
                extract="",
                published_at=datetime(2026, 12, 8, 12, k, tzinfo=UTC),
                embedding=[1.0 if i == k else 0.0 for i in range(384)],
            )
        )
    session.commit()
    event.listen(engine, "before_cursor_execute", record)
    try:
        assert assign_pending(session) == 9
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert 0 < widest < 9  # nine pending articles, chunks of two: never one parameter per article


# ------------------------------------------------ Task 29: only the nearest stories leave the database


def _orthogonal_story(session: Session, k: int, at: datetime) -> int:
    vec = np.zeros(384, dtype=np.float32)
    vec[k] = 1.0
    story = Story(centroid=vec, article_count=1, first_published_at=at, last_published_at=at)
    session.add(story)
    session.commit()
    return story.id


def _pending(session: Session, n: int, k: int, at: datetime) -> int:
    ensure_source(session, make_source())
    vec = np.zeros(384, dtype=np.float32)
    vec[k] = 1.0
    art = Article(
        source_id="src-a",
        canonical_url=f"https://a.example/p{n}",
        title=f"p{n}",
        extract="",
        published_at=at,
        embedding=vec,
    )
    session.add(art)
    session.commit()
    return art.id


def test_the_window_is_not_loaded_only_the_nearest_story_of_each_article(
    session: Session, engine: Engine
) -> None:
    """Task 29: reading every centroid of the 72 h window each cycle cost hundreds of MB. The
    number of story rows that cross the wire is now at most one per pending article."""
    from sqlalchemy import event

    stories = {k: _orthogonal_story(session, k, T0) for k in range(60)}  # 60 stories in the window
    pending = [_pending(session, n, k, T0 + timedelta(hours=1)) for n, k in enumerate((3, 17, 42))]
    fetched = 0

    def count(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal fetched
        if "stories.centroid" in statement and statement.lstrip().upper().startswith("SELECT"):
            fetched += cursor.rowcount

    event.listen(engine, "after_cursor_execute", count)
    try:
        assert assign_pending(session) == 3
    finally:
        event.remove(engine, "after_cursor_execute", count)
    assert fetched <= 3
    story_of = [session.get(Article, i).story_id for i in pending]  # type: ignore[union-attr]
    assert story_of == [stories[3], stories[17], stories[42]]  # they still joined the right ones


def test_a_failing_candidate_query_falls_back_to_the_whole_window(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fast path is an optimisation: if it fails the stories are the same as with the old
    full-window load."""
    _synthetic_corpus(session, seed=5, size=80)
    for article_id in session.scalars(
        select(Article.id).order_by(Article.published_at, Article.id)
    ).all():
        assign_story(session, article_id)
    expected = _snapshot(session)
    _reset(session)

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("no lateral today")

    monkeypatch.setattr("now.cluster._candidate_stories", broken)
    assert assign_pending(session) == 80
    assert _snapshot(session) == expected


def test_the_stories_the_clustering_wrote_are_handed_over_with_their_centroid(
    session: Session,
) -> None:
    """Task 29: the topics stage classifies from these, it does not read them back."""
    old = _orthogonal_story(session, 5, T0)
    untouched = _orthogonal_story(session, 9, T0)
    joins = _pending(session, 0, 5, T0 + timedelta(hours=1))
    new = _pending(session, 1, 77, T0 + timedelta(hours=1))
    touched: dict[int, np.ndarray] = {}
    assert assign_pending(session, touched=touched) == 2
    assert old in touched and untouched not in touched
    new_story = session.get(Article, new).story_id  # type: ignore[union-attr]
    assert new_story in touched and len(touched) == 2
    assert session.get(Article, joins).story_id == old  # type: ignore[union-attr]
    stored = np.asarray(session.get(Story, old).centroid, dtype=np.float32)  # type: ignore[union-attr]
    assert np.allclose(touched[old], stored, atol=1e-5)


@pytest.mark.parametrize("offset_h", [-100, 100])
def test_the_database_picks_its_nearest_story_inside_the_window_only(
    session: Session, offset_h: int
) -> None:
    """Task 29: a more similar story outside +-72 h must not hide the nearer one inside it."""
    at = T0 + timedelta(days=10)
    vec = np.zeros(384, dtype=np.float32)
    vec[0] = 1.0
    outside = Story(
        centroid=vec,
        article_count=1,
        first_published_at=at,
        last_published_at=at + timedelta(hours=offset_h),
    )
    near = vec.copy()
    near[1] = 0.3  # less similar than `outside`, but about 0.96: above the threshold
    inside = Story(
        centroid=near,
        article_count=1,
        first_published_at=at,
        last_published_at=at + timedelta(hours=10),
    )
    session.add_all([outside, inside])
    session.commit()
    art = _pending(session, 0, 0, at)
    assert assign_pending(session) == 1
    assert session.get(Article, art).story_id == inside.id  # type: ignore[union-attr]


# ------------------------------------------------ Task 30: findings of the Opus review of Task 29


def _vec(*coords: float) -> np.ndarray:
    v = np.zeros(384, dtype=np.float32)
    v[: len(coords)] = coords
    return v


def test_an_article_whose_nearest_story_was_moved_away_joins_the_second_nearest(
    session: Session,
) -> None:
    """Opus review of Task 29 (important): B joins S1 and moves its centroid; A, which is nearer to
    S1 than to S2 before that, is now nearer to S2 than to the moved S1 and must join S2, as the
    per-article rule does. Reading only the single nearest story of each article loses S2."""
    t = T0 + timedelta(days=10)
    s1 = Story(centroid=_vec(1.0), article_count=1, first_published_at=t, last_published_at=t)
    a_vec = _vec(0.9, -0.4, 0.1732051)  # 0.90 to S1
    s2_vec = 0.85 * a_vec + 0.5268 * _vec(0, 0, 0, 1.0)  # 0.85 to A, far from B
    s2 = Story(centroid=s2_vec, article_count=1, first_published_at=t, last_published_at=t)
    session.add_all([s1, s2])
    session.commit()
    ensure_source(session, make_source())
    b = Article(
        source_id="src-a",
        canonical_url="https://a.example/B",
        title="B",
        extract="",
        published_at=t + timedelta(hours=1),
        embedding=_vec(0.8, 0.6),  # 0.80 to S1: joins it
    )
    a = Article(
        source_id="src-a",
        canonical_url="https://a.example/A",
        title="A",
        extract="",
        published_at=t + timedelta(hours=2),
        embedding=a_vec,
    )
    session.add_all([a, b])
    session.commit()
    assert assign_pending(session) == 2
    assert session.get(Article, b.id).story_id == s1.id  # type: ignore[union-attr]
    assert session.get(Article, a.id).story_id == s2.id  # type: ignore[union-attr]


def test_the_index_keeps_every_story_when_it_grows() -> None:
    from now.cluster import _Cluster, _Index

    index = _Index(1)  # far too small: it has to grow while stories are added
    for k in range(9):
        index.add(
            _Cluster(
                id=k,
                raw=_vec(*([0.0] * k), 1.0),
                count=1,
                first=T0,
                last=T0 + timedelta(hours=k),
                primary=None,
            )
        )
    lo, hi = 0, 2**62
    for k in range(9):  # each story is still found by its own direction, with its own date
        found = index.nearest(_vec(*([0.0] * k), 1.0), lo, hi)
        assert found is not None and found[0] == k and found[1] > 0.999


def test_a_candidate_query_that_really_fails_does_not_poison_the_transaction(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy import text

    _synthetic_corpus(session, seed=3, size=40)
    order = session.scalars(select(Article.id).order_by(Article.published_at, Article.id)).all()
    for article_id in order:
        assign_story(session, article_id)
    expected = _snapshot(session)
    _reset(session)

    def really_broken(session: Session, *args: object, **kwargs: object) -> list[object]:
        session.execute(text("SELECT 1/0"))  # a database error: the transaction is now aborted
        return []

    monkeypatch.setattr("now.cluster._candidate_stories", really_broken)
    notes: list[str] = []
    assert assign_pending(session, notes=notes) == 40
    assert _snapshot(session) == expected
    assert notes and "candidate query failed" in notes[0]  # a green cycle must say it


def test_the_deadline_is_checked_before_the_chunk_is_read(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _pending(session, 0, 1, T0)

    def never(*args: object, **kwargs: object) -> None:
        raise AssertionError("the candidate query ran after the deadline")

    monkeypatch.setattr("now.cluster._candidate_stories", never)
    assert assign_pending(session, should_stop=lambda: True) == 0


def test_embeddings_made_in_the_same_run_are_not_downloaded_again(
    session: Session, engine: Engine
) -> None:
    """Opus review of Task 29: the embed stage already holds the vectors it just wrote."""
    from sqlalchemy import event

    ids = [_pending(session, n, n, T0 + timedelta(minutes=n)) for n in range(4)]
    store = {
        i: np.asarray(session.get(Article, i).embedding, dtype=np.float32)  # type: ignore[union-attr]
        for i in ids
    }
    session.expire_all()
    pulled = 0

    def count(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal pulled
        # only what is SELECTed travels; the candidate query compares vectors inside the database
        head = re.split(r"\sFROM\s", statement, maxsplit=1)[0]
        if head.lstrip().upper().startswith("SELECT") and "articles.embedding" in head:
            pulled += max(cursor.rowcount, 0)

    event.listen(engine, "after_cursor_execute", count)
    try:
        assert assign_pending(session, embeddings=store) == 4
    finally:
        event.remove(engine, "after_cursor_execute", count)
    assert pulled == 0
    assert len({session.get(Article, i).story_id for i in ids}) == 4  # type: ignore[union-attr]


def test_embed_pending_hands_over_the_vectors_it_writes(session: Session) -> None:
    ensure_source(session, make_source())
    session.add(
        Article(
            source_id="src-a",
            canonical_url="https://a.example/e",
            title="quake",
            extract="x",
            published_at=T0,
        )
    )
    session.commit()
    store: dict[int, np.ndarray] = {}
    assert embed_pending(session, store) == 1
    (art_id,) = store
    stored = np.asarray(session.get(Article, art_id).embedding, dtype=np.float32)  # type: ignore[union-attr]
    assert np.allclose(store[art_id], stored, atol=1e-6)
