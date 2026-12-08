from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine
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


def test_stories_section_filters_by_source_country(engine: Engine, session: Session) -> None:
    client, _ = setup(session, engine)
    gb = seed_story(session, 1, ["gb-a"])
    cl = seed_story(session, 1, ["cl-a"])
    only_cl = [s["id"] for s in client.get("/stories", params={"section": "cl"}).json()["stories"]]
    assert only_cl == [cl.id]
    world = [s["id"] for s in client.get("/stories").json()["stories"]]
    assert sorted(world) == sorted([gb.id, cl.id])
    assert client.get("/stories", params={"section": "world"}).json()["stories"]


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
                    {"text": "c", "article_ids": [], "supported": False, "label": "sin fuente"}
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
    assert body["summary"]["claims"][0]["label"] == "sin fuente"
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
