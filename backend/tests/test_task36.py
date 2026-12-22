"""Task 36: backend findings of the audit (I1, I6, I10, M17, M18, M19)."""

import json
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event
from sqlalchemy.orm import Session

from now import api, ingest, publish, worker
from now.api import create_app
from now.enrich import enrich_story
from now.ingest import ensure_source
from now.models import Article, Story
from now.models import StorySummary as StorySummaryRow
from tests.helpers import make_source

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[2]
REG = [
    make_source(id="one", country="GB"),
    make_source(id="one-science", country="GB", outlet="one"),
    make_source(id="two", country="GB"),
]


class Spy:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        ids = [int(x.split("]")[0]) for x in prompt.split("\n[")[1:]]
        return json.dumps({"claims": [{"text": "Something happened.", "article_ids": ids[:1]}]})


def add_story(session: Session, sources: list[str], start: datetime = NOW) -> Story:
    for s in REG:
        ensure_source(session, s)
    story = Story(article_count=len(sources))
    session.add(story)
    session.flush()
    for i, source in enumerate(sources):
        add_article(session, story, source, start + timedelta(minutes=i))
    session.commit()
    return story


def add_article(session: Session, story: Story, source: str, at: datetime) -> Article:
    n = f"{story.id}-{at.isoformat()}-{source}"
    article = Article(
        source_id=source,
        canonical_url=f"https://a.example/{n}",
        title=f"Title {n}",
        extract="",
        published_at=at,
        story_id=story.id,
    )
    session.add(article)
    story.last_published_at = max(story.last_published_at or at, at)
    story.first_published_at = min(story.first_published_at or at, at)
    session.flush()
    return article


# ---------------------------------------------------------------- I1: summaries


def test_a_long_story_is_summarised_from_its_first_and_latest_reports(session: Session) -> None:
    story = add_story(session, ["one"] * 20)
    spy = Spy()
    assert enrich_story(session, spy, story.id, {"one"})
    ids = [a.id for a in session.query(Article).order_by(Article.published_at)]
    shown = [i for i in ids if f"\n[{i}] " in spy.prompts[0]]
    assert shown == ids[:4] + ids[-8:]


def test_a_new_report_on_a_long_story_changes_its_summary(session: Session) -> None:
    story = add_story(session, ["one"] * 20)
    spy = Spy()
    enrich_story(session, spy, story.id, {"one"})
    add_article(session, story, "one", NOW + timedelta(hours=1))
    session.commit()
    assert enrich_story(session, spy, story.id, {"one"}) is True


def test_a_checked_story_with_nothing_new_leaves_the_candidates(session: Session) -> None:
    story = add_story(session, ["one", "one"], start=datetime.now(UTC) - timedelta(hours=3))
    spy = Spy()
    enrich_story(session, spy, story.id, {"one"})
    row = session.get(StorySummaryRow, story.id)
    assert row is not None
    row.created_at = datetime.now(UTC) - timedelta(hours=2)
    # a report that does not change what the model reads (its source is not trusted)
    add_article(session, story, "two", datetime.now(UTC) - timedelta(hours=1))
    session.commit()
    cutoff = datetime.now(UTC) - timedelta(hours=72)
    assert worker.enrich_candidates(session, cutoff, 30, {"one"}) == [story.id]
    assert enrich_story(session, spy, story.id, {"one"}) is False
    assert len(spy.prompts) == 1
    assert worker.enrich_candidates(session, cutoff, 30, {"one"}) == []


def _outdated(session: Session, story: Story) -> None:
    session.add(
        StorySummaryRow(
            story_id=story.id,
            content_hash="old",
            summary_json={"claims": []},
            created_at=NOW - timedelta(days=1),
        )
    )


def test_outdated_summaries_do_not_take_every_slot(session: Session) -> None:
    stale = [add_story(session, ["one"] * 5) for _ in range(10)]
    for s in stale:
        _outdated(session, s)
    missing = [add_story(session, ["one"] * 2) for _ in range(10)]
    session.commit()
    cutoff = NOW - timedelta(hours=72)
    got = set(worker.enrich_candidates(session, cutoff, 6, {"one"}))
    assert len(got & {s.id for s in missing}) == 4
    assert len(got & {s.id for s in stale}) == 2


@pytest.mark.parametrize("kind", ["stale", "missing"])
def test_slots_nobody_else_wants_are_used(session: Session, kind: str) -> None:
    stories = [add_story(session, ["one"] * 2) for _ in range(8)]
    if kind == "stale":
        for s in stories:
            _outdated(session, s)
    session.commit()
    assert len(worker.enrich_candidates(session, NOW - timedelta(hours=72), 6, {"one"})) == 6


# ---------------------------------------------------------------- I6: coverage marks by outlet


def test_two_feeds_of_one_outlet_draw_no_coverage(session: Session, engine: Engine) -> None:
    story = add_story(session, ["one", "one-science"])
    client = TestClient(create_app(engine, REG, now=lambda: NOW))
    body = client.get(f"/stories/{story.id}").json()
    assert body["outlet_count"] == 1 and body["coverage"] is None


# ---------------------------------------------------------------- I10: cached reads


def _statements(engine: Engine) -> tuple[list[str], object]:
    seen: list[str] = []

    def record(_c: object, _cur: object, statement: str, *_a: object) -> None:
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    return seen, record


@pytest.mark.parametrize("path", ["/stories/{id}", "/stories/{id}?lang=es", "/sources"])
def test_detail_and_sources_are_read_once_per_ttl(
    session: Session, engine: Engine, path: str
) -> None:
    url = path.format(id=add_story(session, ["one", "two"]).id)
    clock = [NOW]
    client = TestClient(create_app(engine, REG, now=lambda: clock[0], cache_ttl_s=300.0))
    seen, record = _statements(engine)
    try:
        first = client.get(url).json()
        read = len(seen)
        assert read and client.get(url).json() == first and len(seen) == read
        clock[0] = NOW + timedelta(seconds=301)
        client.get(url)
        assert len(seen) > read
    finally:
        event.remove(engine, "before_cursor_execute", record)


def test_the_cache_is_bounded(
    session: Session, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api, "DETAIL_CACHE_MAX", 2)
    ids = [add_story(session, ["one", "two"]).id for _ in range(3)]
    client = TestClient(create_app(engine, REG, now=lambda: NOW, cache_ttl_s=300.0))
    for i in ids:
        client.get(f"/stories/{i}")
    seen, record = _statements(engine)
    try:
        client.get(f"/stories/{ids[2]}")
        assert not seen
        client.get(f"/stories/{ids[0]}")  # the oldest was dropped
        assert seen
    finally:
        event.remove(engine, "before_cursor_execute", record)


def test_an_opml_import_is_seen_in_sources_at_once(session: Session, engine: Engine) -> None:
    token = "t" * 20
    client = TestClient(
        create_app(engine, REG, now=lambda: NOW, cache_ttl_s=300.0, admin_token=token)
    )
    before = client.get("/sources").json()["total"]
    opml = '<opml><body><outline text="X" xmlUrl="https://x.example/rss"/></body></opml>'
    r = client.post("/sources/opml", content=opml, headers={"Authorization": f"Bearer {token}"})
    assert r.json()["created"] == 1
    assert client.get("/sources").json()["total"] == before + 1


# ---------------------------------------------------------------- M17, M18, M19


class FakeD1:
    def query(self, sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
        return []


def test_publish_counts_the_pages_too_big_to_store(
    session: Session, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(publish, "MAX_BODY_BYTES", 10)
    result = publish.publish(engine, REG, FakeD1(), NOW)  # type: ignore[arg-type]
    assert result.oversized == result.written + result.oversized > 0


@pytest.mark.parametrize(("ahead", "kept"), [(5, True), (30, False), (23 * 60, False)])
def test_a_date_well_ahead_of_now_takes_the_fetch_time(ahead: int, kept: bool) -> None:
    at = NOW + timedelta(minutes=ahead)
    assert ingest._effective_date(at, NOW) == (at if kept else NOW)


def test_a_missing_asset_is_a_404_not_the_app() -> None:
    rules = tomllib.loads((ROOT / "netlify.toml").read_text())["redirects"]
    froms = [r["from"] for r in rules]
    rule = rules[froms.index("/assets/*")]
    assert rule["status"] == 404 and not rule.get("force")  # an existing file is still served
    assert froms.index("/assets/*") < froms.index("/*")


# ---------------------------------------------------------------- Task 36


def test_lists_and_story_pages_say_how_many_outlets_used_a_wire(
    session: Session, engine: Engine
) -> None:
    story = add_story(session, ["one", "one-science", "two"])
    for article in session.query(Article):
        article.agency = "AFP"
    session.commit()
    client = TestClient(create_app(engine, REG, now=lambda: NOW))
    card = client.get("/digest").json()["stories"][0]
    page = client.get(f"/stories/{story.id}").json()
    assert card["wire_outlet_count"] == page["wire_outlet_count"] == 2 == card["outlet_count"]
    snaps = publish.build_snapshots(engine, REG, NOW)
    for key in ("list:digest:world:trend", "list:stories:world:trend"):
        assert json.loads(snaps[key])["stories"][0]["wire_outlet_count"] == 2
    for lang in ("en", "es"):
        assert json.loads(snaps[f"story:{story.id}:{lang}"])["wire_outlet_count"] == 2
