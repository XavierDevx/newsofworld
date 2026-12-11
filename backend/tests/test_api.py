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
    varied: bool = False,
    gap_h: float = 1.0,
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
            published_at=last - timedelta(hours=(n - 1 - i) * gap_h),
            extract=(" ".join(f"w{story.id}x{i}y{j}" for j in range(20)) if varied else "extract"),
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


def test_a_card_names_its_outlets_countries_and_shows_the_coverage_marks(
    engine: Engine, session: Session
) -> None:
    """Task 15: what a list row needs. Three outlets by first report, the count of all of them,
    the countries (most articles first), and the story's articles on its own 0-100 time axis."""
    client, _ = setup(session, engine)
    seed_story(session, 5, ["gb-a", "cl-a", "gb-a", "gb-a", "cl-a"], agency="reuters")
    card = client.get("/stories").json()["stories"][0]
    assert [o["id"] for o in card["outlets"]] == ["gb-a", "cl-a"]
    assert all(o["name"] for o in card["outlets"]) and card["outlet_count"] == 2
    assert card["countries"] == ["GB", "CL"]  # three GB articles against two CL
    marks = card["coverage"]
    assert [m["at"] for m in marks] == [0.0, 25.0, 50.0, 75.0, 100.0]
    assert all(m["wire"] for m in marks)


def test_a_card_lists_at_most_three_outlets_but_counts_them_all(
    engine: Engine, session: Session
) -> None:
    reg = [make_source(id=f"o{i}", country="CL" if i else "GB") for i in range(5)]
    for r in reg:
        ensure_source(session, r)
    session.commit()
    client = TestClient(create_app(engine, reg, now=lambda: NOW))
    seed_story(session, 5, [f"o{i}" for i in range(5)])
    card = client.get("/digest").json()["stories"][0]
    assert [o["id"] for o in card["outlets"]] == ["o0", "o1", "o2"]
    assert card["outlet_count"] == 5 and card["countries"] == ["CL", "GB"]


def test_sections_of_one_outlet_are_one_outlet_in_the_card_and_the_count(
    engine: Engine, session: Session
) -> None:
    """Task 27: BBC World and BBC Health on one story are one outlet, named as the main feed."""
    reg = [
        make_source(id="bbc-world", country="GB", name="BBC World"),
        make_source(id="bbc-health", country="GB", name="BBC Health", outlet="bbc-world"),
        make_source(id="other", country="CL"),
    ]
    for r in reg:
        ensure_source(session, r)
    session.commit()
    client = TestClient(create_app(engine, reg, now=lambda: NOW))
    seed_story(session, 3, ["bbc-world", "bbc-health", "other"])
    card = client.get("/digest").json()["stories"][0]
    assert [o["id"] for o in card["outlets"]] == ["bbc-world", "other"]
    assert card["outlets"][0]["name"] == "BBC World"
    assert card["outlet_count"] == 2 and card["independent_sources"] == 2


def test_a_card_has_no_coverage_marks_when_there_is_nothing_to_draw(
    engine: Engine, session: Session
) -> None:
    """One outlet, or every article at the same instant: null, the same rule as the story page."""
    client, _ = setup(session, engine)
    one = seed_story(session, 3, ["gb-a"], tag="one")
    same = seed_story(session, 2, ["gb-a", "cl-a"], tag="same")
    for a in session.query(Article).filter(Article.story_id == same.id):
        a.published_at = NOW - timedelta(hours=2)
    session.commit()
    cards = {c["id"]: c for c in client.get("/digest").json()["stories"]}
    assert cards[one.id]["coverage"] is None and cards[same.id]["coverage"] is None
    assert cards[one.id]["outlet_count"] == 1 and cards[one.id]["countries"] == ["GB"]


def test_a_card_caps_the_coverage_marks_and_keeps_the_first_and_last(
    engine: Engine, session: Session
) -> None:
    client, _ = setup(session, engine)
    seed_story(session, 60, ["gb-a", "cl-a"])
    marks = client.get("/stories").json()["stories"][0]["coverage"]
    assert len(marks) == 24 and marks[0]["at"] == 0.0 and marks[-1]["at"] == 100.0
    assert [m["at"] for m in marks] == sorted(m["at"] for m in marks)


def test_international_and_unknown_countries_are_not_counted(
    engine: Engine, session: Session
) -> None:
    reg = [
        make_source(id="intl", country="INT"),
        make_source(id="gb-a", country="GB"),
    ]
    for r in reg:
        ensure_source(session, r)
    session.commit()
    client = TestClient(create_app(engine, reg, now=lambda: NOW))
    seed_story(session, 2, ["intl", "gb-a"])
    assert client.get("/digest").json()["stories"][0]["countries"] == ["GB"]


def test_sort_recent_puts_the_newest_report_first_and_trend_is_the_default(
    engine: Engine, session: Session
) -> None:
    client, _ = setup(session, engine)
    broad = seed_story(
        session, 4, ["gb-a", "cl-a"], age_h=3, tag="broad"
    )  # most coverage, not the newest
    fresh = seed_story(session, 1, ["gb-a"], age_h=1, tag="fresh")
    mid = seed_story(session, 1, ["cl-a"], age_h=5, tag="mid")
    for path in ("/digest", "/stories"):
        trend = [s["id"] for s in client.get(path).json()["stories"]]
        assert trend == [
            s["id"] for s in client.get(path, params={"sort": "trend"}).json()["stories"]
        ]
        assert trend[0] == broad.id
        recent = client.get(path, params={"sort": "recent"}).json()
        assert [s["id"] for s in recent["stories"]] == [fresh.id, broad.id, mid.id]
        assert recent["end"] is True
    # it respects the section and the window like the default order
    old = seed_story(session, 1, ["gb-a"], age_h=30, tag="old")
    ids = [s["id"] for s in client.get("/digest", params={"sort": "recent"}).json()["stories"]]
    assert old.id not in ids
    ids = [s["id"] for s in client.get("/stories", params={"sort": "recent"}).json()["stories"]]
    assert ids[0] == fresh.id and old.id in ids


def test_an_unknown_sort_is_rejected(engine: Engine, session: Session) -> None:
    client, _ = setup(session, engine)
    for path in ("/stories", "/digest"):
        for bad in ("newest", "RECENT", "", "score"):
            assert client.get(path, params={"sort": bad}).status_code == 422, (path, bad)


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


def test_story_detail_serves_the_summary_in_the_language_asked_with_english_as_the_fallback(
    engine: Engine, session: Session
) -> None:
    """Task 16: ?lang=es gives the stored Spanish claims, anything missing gives English, and the
    answer always says which language the claims are really in."""
    client, _ = setup(session, engine)
    both = seed_story(session, 2, ["gb-a", "cl-a"], tag="both")
    only_en = seed_story(session, 2, ["gb-a", "cl-a"], tag="en")
    claim = {"article_ids": [1], "supported": True, "label": None}
    session.add(
        StorySummary(
            story_id=both.id,
            content_hash="h",
            summary_json={
                "claims": [{"text": "Quake.", **claim}],
                "translations": {"es": {"claims": [{"text": "Sismo.", **claim}]}},
            },
        )
    )
    session.add(
        StorySummary(
            story_id=only_en.id,
            content_hash="h",
            summary_json={"claims": [{"text": "Quake.", **claim}]},
        )
    )
    session.commit()

    def summary(story: Story, **params: str) -> dict[str, object] | None:
        return client.get(f"/stories/{story.id}", params=params).json()["summary"]

    assert summary(both) == {"claims": [{"text": "Quake.", **claim}], "lang": "en"}
    assert summary(both, lang="en") == summary(both)
    assert summary(both, lang="es") == {"claims": [{"text": "Sismo.", **claim}], "lang": "es"}
    # no Spanish stored: English, and it says so
    assert summary(only_en, lang="es") == {"claims": [{"text": "Quake.", **claim}], "lang": "en"}
    # no summary at all stays null, in either language
    bare = seed_story(session, 1, ["gb-a"], tag="bare")
    assert summary(bare, lang="es") is None
    # the translations are never sent twice: a list card is English with its language
    card = next(c for c in client.get("/digest").json()["stories"] if c["id"] == both.id)
    assert card["summary"] == {"claims": [{"text": "Quake.", **claim}], "lang": "en"}
    assert "translations" not in str(card)
    for bad in ("fr", "ES", "", "es "):
        assert client.get(f"/stories/{both.id}", params={"lang": bad}).status_code == 422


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


# ---------------------------------------------------------------- Task 30: list cache


def _cached_client(
    engine: Engine, session: Session, ttl: float
) -> tuple[TestClient, list[datetime], list[SourceEntry]]:
    reg = registry(make_source(id="gb-a", country="GB"), make_source(id="gb-b", country="GB"))
    for s in reg:
        ensure_source(session, s)
    session.commit()
    clock = [NOW]
    client = TestClient(create_app(engine, reg, now=lambda: clock[0], cache_ttl_s=ttl))
    return client, clock, reg


def test_the_list_is_kept_for_the_ttl_and_read_again_after_it(
    engine: Engine, session: Session
) -> None:
    client, clock, _ = _cached_client(engine, session, 300.0)
    seed_story(session, 2, ["gb-a", "gb-b"], tag="one")
    assert len(client.get("/digest").json()["stories"]) == 1
    seed_story(session, 2, ["gb-a", "gb-b"], tag="two")
    clock[0] = NOW + timedelta(seconds=299)
    assert len(client.get("/digest").json()["stories"]) == 1  # still the kept list
    clock[0] = NOW + timedelta(seconds=300)
    assert len(client.get("/digest").json()["stories"]) == 2


def test_a_ttl_of_zero_reads_every_time(engine: Engine, session: Session) -> None:
    client, _, _ = _cached_client(engine, session, 0.0)
    seed_story(session, 2, ["gb-a", "gb-b"], tag="one")
    assert len(client.get("/digest").json()["stories"]) == 1
    seed_story(session, 2, ["gb-a", "gb-b"], tag="two")
    assert len(client.get("/digest").json()["stories"]) == 2


def test_each_section_and_sort_has_its_own_kept_list(engine: Engine, session: Session) -> None:
    client, _, _ = _cached_client(engine, session, 300.0)
    seed_story(session, 2, ["gb-a", "gb-b"], tag="one")
    assert len(client.get("/digest").json()["stories"]) == 1
    seed_story(session, 2, ["gb-a", "gb-b"], tag="two")
    # another key is not served from the list kept for /digest
    assert len(client.get("/stories").json()["stories"]) == 2
    assert len(client.get("/digest?sort=recent").json()["stories"]) == 2
    assert len(client.get("/digest").json()["stories"]) == 1


def test_a_kept_list_does_not_hide_a_story_detail(engine: Engine, session: Session) -> None:
    client, _, _ = _cached_client(engine, session, 300.0)
    story = seed_story(session, 2, ["gb-a", "gb-b"], tag="one")
    client.get("/digest")
    assert client.get(f"/stories/{story.id}").status_code == 200


# ---------------------------------------------------------------- Task 31: bounded ranking


def _random_world(session: Session, n_stories: int) -> list[SourceEntry]:
    import random

    rng = random.Random(31)
    reg = [
        make_source(id=f"s{i}", country=c, quality=q)
        for i, (c, q) in enumerate(
            [("GB", "high"), ("CL", "medium"), ("US", "low"), ("CL", "high"), ("FR", "medium")]
        )
    ]
    for s in reg:
        ensure_source(session, s)
    session.commit()
    ids = [e.id for e in reg]
    for k in range(n_stories):
        story = seed_story(
            session,
            rng.choice([1, 1, 1, 2, 3, 5, 9, 14]),
            rng.sample(ids, rng.randint(1, len(ids))),
            age_h=rng.uniform(0.2, 160),
            tag=f"r{k}",
            agency=rng.choice([None, None, "reuters", "afp"]),
            varied=rng.random() < 0.6,
        )
        story.topic = rng.choice([None, "sport", "tech", "health", "business", "screen"])
        story.chile = rng.random() < 0.3
    session.commit()
    return reg


def test_the_bounded_ranking_gives_the_same_lists_as_reading_every_story(
    engine: Engine, session: Session
) -> None:
    reg = _random_world(session, 450)
    full = TestClient(create_app(engine, reg, now=lambda: NOW, exhaustive_ranking=True))
    # a tiny batch makes the stop condition decide the result many times over
    for batch in (None, 4, 9):
        fast = TestClient(create_app(engine, reg, now=lambda: NOW, ranking_batch=batch))
        for path in ("/digest", "/stories"):
            for section in ("world", "chile", "sport", "tech", "health", "business", "screen"):
                for sort in ("trend", "recent"):
                    q = f"{path}?section={section}&sort={sort}"
                    assert fast.get(q).json() == full.get(q).json(), (batch, q)


def test_the_bounded_ranking_reads_far_fewer_articles_than_the_window_holds(
    engine: Engine, session: Session
) -> None:
    reg = _random_world(session, 450)
    total = session.query(Article).count()
    seen = 0

    def count(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal seen
        if statement.lstrip().startswith("SELECT articles.id, articles.source_id"):
            seen += max(cursor.rowcount, 0)

    client = TestClient(create_app(engine, reg, now=lambda: NOW))
    event.listen(engine, "after_cursor_execute", count)
    try:
        assert len(client.get("/stories").json()["stories"]) == 50
    finally:
        event.remove(engine, "after_cursor_execute", count)
    assert 0 < seen < total / 2, (seen, total)


def test_the_bounded_ranking_visits_more_stories_when_the_best_ones_are_not_the_biggest(
    engine: Engine, session: Session
) -> None:
    """A story with many articles from one wire has a high bound but a low score: the visit must
    go on until the bound of the unseen falls below the best scores."""
    reg = [make_source(id="gb-a", quality="high"), make_source(id="gb-b", quality="high")]
    for s in reg:
        ensure_source(session, s)
    session.commit()
    for k in range(130):  # many articles, one wire: one independent source each
        seed_story(session, 12, ["gb-a"], age_h=1.0, tag=f"wire{k}", agency="reuters")
    real = [seed_story(session, 2, ["gb-a", "gb-b"], age_h=1.0, tag=f"real{k}") for k in range(5)]
    fast = TestClient(create_app(engine, reg, now=lambda: NOW)).get("/digest").json()["stories"]
    full = (
        TestClient(create_app(engine, reg, now=lambda: NOW, exhaustive_ranking=True))
        .get("/digest")
        .json()["stories"]
    )
    assert fast == full
    assert {s.id for s in real} <= {c["id"] for c in fast}


def _same_lists(engine: Engine, reg: list[SourceEntry], batch: int) -> list[dict[str, object]]:
    fast = TestClient(create_app(engine, reg, now=lambda: NOW, ranking_batch=batch))
    full = TestClient(create_app(engine, reg, now=lambda: NOW, exhaustive_ranking=True))
    got = fast.get("/digest").json()["stories"]
    assert got == full.get("/digest").json()["stories"]
    return got  # type: ignore[no-any-return]


def test_a_story_with_many_independent_sources_that_is_older_is_not_missed(
    engine: Engine, session: Session
) -> None:
    """Many fresh single-article stories fill the first pages; the older story with eight
    independent sources scores higher, and only a bound that counts its sources finds it."""
    reg = [make_source(id=f"o{i}", quality="high") for i in range(8)]
    for s in reg:
        ensure_source(session, s)
    session.commit()
    for k in range(24):
        seed_story(session, 1, ["o0"], age_h=1.0, tag=f"fresh{k}", varied=True)
    big = seed_story(session, 8, [e.id for e in reg], age_h=14.0, tag="big", varied=True, gap_h=1.0)
    got = _same_lists(engine, reg, 2)
    assert got[0]["id"] == big.id


def test_a_burst_of_reports_that_is_not_the_biggest_story_is_not_missed(
    engine: Engine, session: Session
) -> None:
    """The velocity (sources per hour) lifts a score up to twice: a bound without it misses a
    burst that is behind slower stories of the same size."""
    reg = [make_source(id=f"o{i}", quality="high") for i in range(2)]
    for s in reg:
        ensure_source(session, s)
    session.commit()
    burst = seed_story(session, 2, ["o0", "o1"], age_h=1.0, tag="burst", varied=True, gap_h=0.1)
    for k in range(24):  # two sources over ten hours
        seed_story(session, 2, ["o0", "o1"], age_h=1.0, tag=f"slow{k}", varied=True, gap_h=10.0)
    got = _same_lists(engine, reg, 2)
    assert got[0]["id"] == burst.id


# ---------------------------------------------------------------- Task 31: findings of the review


def test_one_ranking_reads_one_snapshot_even_if_the_worker_commits_in_between(
    engine: Engine, session: Session
) -> None:
    """The visit is several statements. After the first page the worker deletes the articles of the
    best story: a request that read on in read-committed mode would lose it from the list."""
    reg = _random_world(session, 60)
    baseline = TestClient(create_app(engine, reg, now=lambda: NOW)).get("/stories").json()
    top_id = baseline["stories"][0]["id"]
    fired = False

    def worker_commits(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal fired
        if not fired and " AS bound" in statement:
            fired = True
            with engine.begin() as other:
                other.execute(Article.__table__.delete().where(Article.story_id == top_id))

    client = TestClient(create_app(engine, reg, now=lambda: NOW, ranking_batch=7))
    event.listen(engine, "after_cursor_execute", worker_commits)
    try:
        got = client.get("/stories").json()
    finally:
        event.remove(engine, "after_cursor_execute", worker_commits)
    assert fired
    assert [c["id"] for c in got["stories"]] == [c["id"] for c in baseline["stories"]]


def test_an_expired_list_is_rebuilt_once_however_many_requests_arrive(
    engine: Engine, session: Session
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    reg = _random_world(session, 40)
    client = TestClient(create_app(engine, reg, now=lambda: NOW, cache_ttl_s=300.0))
    pages = 0

    def count(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal pages
        if " AS bound" in statement:
            pages += 1

    event.listen(engine, "after_cursor_execute", count)
    try:
        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(lambda _: client.get("/digest").json(), range(8)))
    finally:
        event.remove(engine, "after_cursor_execute", count)
    assert all(a == answers[0] for a in answers)
    assert pages == 1


def test_a_story_that_counts_articles_but_has_none_is_not_listed(
    engine: Engine, session: Session
) -> None:
    reg = [make_source(id="gb-a"), make_source(id="gb-b")]
    for e in reg:
        ensure_source(session, e)
    for k in range(25):  # more than a list holds, so a ghost inside the cut would show
        seed_story(session, 2, ["gb-a", "gb-b"], age_h=2.0 + k / 10, tag=f"g{k}", varied=True)
    ghost = Story(
        article_count=3, first_published_at=NOW, last_published_at=NOW - timedelta(minutes=1)
    )
    session.add(ghost)
    session.commit()
    full = TestClient(create_app(engine, reg, now=lambda: NOW, exhaustive_ranking=True))
    for sort in ("recent", "trend"):
        got = TestClient(create_app(engine, reg, now=lambda: NOW)).get(f"/digest?sort={sort}")
        assert ghost.id not in {c["id"] for c in got.json()["stories"]}
        assert got.json() == full.get(f"/digest?sort={sort}").json()
        assert len(got.json()["stories"]) == 20


def test_summaries_are_read_only_for_the_stories_that_are_listed(
    engine: Engine, session: Session
) -> None:
    reg = [make_source(id="gb-a"), make_source(id="gb-b")]
    for s in reg:
        ensure_source(session, s)
    for k in range(45):
        st = seed_story(session, 2, ["gb-a", "gb-b"], age_h=1.0 + k / 10, tag=f"m{k}", varied=True)
        session.add(
            StorySummary(
                story_id=st.id,
                content_hash="h",
                summary_json={"claims": [{"text": "c", "article_ids": []}]},
            )
        )
    session.commit()
    read = 0

    def count(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        nonlocal read
        if statement.lstrip().startswith("SELECT story_summaries"):
            read += max(cursor.rowcount, 0)

    client = TestClient(create_app(engine, reg, now=lambda: NOW, ranking_batch=45))
    event.listen(engine, "after_cursor_execute", count)
    try:
        assert len(client.get("/digest").json()["stories"]) == 20
    finally:
        event.remove(engine, "after_cursor_execute", count)
    assert read == 20
