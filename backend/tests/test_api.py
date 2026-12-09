from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine, event
from sqlalchemy.orm import Session

from now.api import create_app
from now.ingest import ensure_source
from now.models import Article, Source, Story, StorySummary
from now.registry import SourceEntry
from tests.helpers import make_source

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def seed_story(
    session: Session,
    n: int,
    sources: list[str],
    *,
    age_h: float = 1.0,
    tag: str = "s",
    agency: str | None = None,
) -> Story:
    """A story with n articles spread over `sources`, the latest `age_h` hours old."""
    last = NOW - timedelta(hours=age_h)
    story = Story(
        article_count=n, first_published_at=last - timedelta(hours=n), last_published_at=last
    )
    session.add(story)
    session.flush()
    arts = []
    for i in range(n):
        a = Article(
            source_id=sources[i % len(sources)],
            canonical_url=f"https://x.example/{tag}-{story.id}-{i}",
            title=f"{tag} story {story.id} article {i}",
            published_at=last - timedelta(hours=n - 1 - i),
            extract="extract",
            agency=agency,
            story_id=story.id,
        )
        session.add(a)
        arts.append(a)
    session.flush()
    story.primary_article_id = arts[0].id
    story.first_published_at = arts[0].published_at
    session.commit()
    return story


def registry(*entries: SourceEntry) -> list[SourceEntry]:
    return list(entries)


def setup(session: Session, engine: Engine) -> tuple[TestClient, list[SourceEntry]]:
    reg = registry(
        make_source(id="gb-a", country="GB", editorial_line="Generalist", quality="high"),
        make_source(id="cl-a", country="CL", editorial_line="Chilean daily", quality="medium"),
    )
    for s in reg:
        ensure_source(session, s)
    session.commit()
    return TestClient(create_app(engine, reg, now=lambda: NOW)), reg


def test_digest_empty_day_returns_end_marker(engine: Engine, session: Session) -> None:
    client, _ = setup(session, engine)
    resp = client.get("/digest")
    assert resp.status_code == 200
    assert resp.json() == {"stories": [], "end": True}


def test_digest_has_at_most_20_stories_and_end_marker(engine: Engine, session: Session) -> None:
    client, _ = setup(session, engine)
    for _ in range(25):
        seed_story(session, 1, ["gb-a"])
    body = client.get("/digest").json()
    assert len(body["stories"]) == 20
    assert body["end"] is True


def test_digest_only_covers_last_24h_and_ranks_by_independent_sources(
    engine: Engine, session: Session
) -> None:
    client, _ = setup(session, engine)
    old = seed_story(session, 2, ["gb-a", "cl-a"], age_h=30)
    wire = seed_story(session, 3, ["gb-a", "cl-a"], agency="reuters", tag="wire")  # 1 origin
    broad = seed_story(session, 2, ["gb-a", "cl-a"], tag="broad")  # 2 origins
    ids = [s["id"] for s in client.get("/digest").json()["stories"]]
    assert old.id not in ids
    assert ids == [broad.id, wire.id]


def test_world_section_is_everything_but_sport_and_the_default(
    engine: Engine, session: Session
) -> None:
    """Sport lives only in its own section; a story with no topic (or any other) stays in World."""
    client, _ = setup(session, engine)
    gb = seed_story(session, 1, ["gb-a"], tag="gb")
    cl = seed_story(session, 1, ["cl-a"], tag="cl")
    biz = seed_story(session, 1, ["gb-a"], tag="biz")
    match = seed_story(session, 3, ["gb-a", "cl-a", "gb-a"], tag="match")
    biz.topic, match.topic = "business", "sport"
    session.commit()
    world = sorted([gb.id, cl.id, biz.id])
    assert sorted(s["id"] for s in client.get("/stories").json()["stories"]) == world
    for path in ("/stories", "/digest"):
        got = client.get(path, params={"section": "world"}).json()["stories"]
        assert sorted(s["id"] for s in got) == world, path
        sport = client.get(path, params={"section": "sport"}).json()["stories"]
        assert [s["id"] for s in sport] == [match.id] and sport[0]["topic"] == "sport"


def test_chile_section_needs_a_chilean_story_and_half_of_it_from_chilean_outlets(
    engine: Engine, session: Session
) -> None:
    """Neither signal alone: a Chilean outlet covering a foreign story reads as foreign, and a
    foreign wire story that one Chilean outlet republished is under half."""
    client, _ = setup(session, engine)
    seed_story(session, 1, ["gb-a"], tag="foreign").chile = False
    only_cl = seed_story(session, 2, ["cl-a"], tag="cl")
    half = seed_story(session, 2, ["cl-a", "gb-a"], tag="half")  # exactly half: in
    one_in_three = seed_story(session, 3, ["cl-a", "gb-a", "gb-a"], tag="third")  # a third: out
    chilean_outlet_abroad = seed_story(session, 1, ["cl-a"], tag="abroad")  # reads as foreign
    not_yet = seed_story(session, 1, ["cl-a"], tag="unclassified")  # the worker has not seen it
    only_cl.chile = half.chile = one_in_three.chile = True
    chilean_outlet_abroad.chile = False
    session.commit()
    for path in ("/stories", "/digest"):
        got = [s["id"] for s in client.get(path, params={"section": "chile"}).json()["stories"]]
        assert sorted(got) == sorted([only_cl.id, half.id]), path
        for out in (one_in_three, chilean_outlet_abroad, not_yet):
            assert out.id not in got


def test_listing_never_loads_a_vector(engine: Engine, session: Session) -> None:
    """A centroid or an article embedding is 1.5 KB: 10 000 stories would not fit the API machine."""
    client, _ = setup(session, engine)
    seed_story(session, 2, ["gb-a", "cl-a"])
    seen: list[str] = []

    def record(_c: object, _cur: object, statement: str, *_a: object) -> None:
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        for path in ("/stories", "/digest", "/stories?section=chile", "/stories/1"):
            assert client.get(path).status_code in (200, 404)
    finally:
        event.remove(engine, "before_cursor_execute", record)
    selects = [q for q in seen if q.lstrip().upper().startswith("SELECT")]
    assert selects
    for query in selects:
        assert "centroid" not in query and "embedding" not in query, query[:120]


def test_topic_sections_return_only_stories_with_that_topic(
    engine: Engine, session: Session
) -> None:
    client, _ = setup(session, engine)
    stories = {t: seed_story(session, 1, ["gb-a"], tag=t) for t in ("business", "tech", "none")}
    stories["business"].topic, stories["tech"].topic = "business", "tech"
    session.commit()
    for topic in ("business", "tech"):
        got = client.get("/stories", params={"section": topic}).json()["stories"]
        assert [s["id"] for s in got] == [stories[topic].id]
        assert got[0]["topic"] == topic
    for empty in ("health", "screen"):
        assert client.get("/digest", params={"section": empty}).json() == {
            "stories": [],
            "end": True,
        }
    # a story with no topic is only in the world section, and its card says so
    card = next(
        s for s in client.get("/stories").json()["stories"] if s["id"] == stories["none"].id
    )
    assert card["topic"] is None


def test_an_unknown_section_is_rejected(engine: Engine, session: Session) -> None:
    """The old country-code form (`cl`) is gone: a fixed set, anything else is a 422."""
    client, _ = setup(session, engine)
    for path in ("/stories", "/digest"):
        for bad in ("cl", "CL", "sports", "deportes", "", "world "):
            assert client.get(path, params={"section": bad}).status_code == 422, (path, bad)


def test_story_detail_includes_source_profile_and_primary_article(
    engine: Engine, session: Session
) -> None:
    client, _ = setup(session, engine)
    story = seed_story(session, 2, ["gb-a", "cl-a"])
    session.add(
        StorySummary(
            story_id=story.id,
            content_hash="h",
            summary_json={
                "claims": [
                    {"text": "c", "article_ids": [], "supported": False, "label": "no source"}
                ]
            },
        )
    )
    session.commit()
    body = client.get(f"/stories/{story.id}").json()
    assert body["primary_article"]["id"] == story.primary_article_id
    assert body["independent_sources"] == 2
    by_source = {a["source"]["id"]: a["source"] for a in body["articles"]}
    assert by_source["gb-a"]["editorial_line"] == "Generalist"
    assert by_source["cl-a"]["quality"] == "medium"
    assert by_source["gb-a"]["provenance"] == "test fixture"
    assert body["summary"]["claims"][0]["label"] == "no source"
    # no single left-right score, and no internals leaked
    flat = str(body).lower()
    assert "centroid" not in flat and "embedding" not in flat and "left" not in flat


def test_story_detail_404(engine: Engine, session: Session) -> None:
    client, _ = setup(session, engine)
    assert client.get("/stories/999").status_code == 404


def test_sources_lists_registry_profiles_and_imported_without_profile(
    engine: Engine, session: Session
) -> None:
    client, _ = setup(session, engine)
    session.add(
        Source(
            id="opml-x",
            name="Imported",
            feed_url="https://i.example/rss",
            access_policy="link_only",
        )
    )
    session.commit()
    by_id = {s["id"]: s for s in client.get("/sources").json()["sources"]}
    assert by_id["gb-a"]["profile_available"] is True
    assert by_id["gb-a"]["ownership"] == "test"
    assert by_id["opml-x"]["profile_available"] is False
    assert "editorial_line" not in by_id["opml-x"]
