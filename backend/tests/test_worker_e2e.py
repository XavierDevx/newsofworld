import json
import re
from dataclasses import asdict, replace
from pathlib import Path

import httpx
import numpy as np
import pytest
import yaml
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from now import cluster
from now.config import Settings
from now.models import EMBEDDING_DIM, Article, Source, Story, StorySummary
from now.registry import SourceEntry
from now.trend import ArticleRow, independent_source_count
from now.worker import CYCLE_LOCK_KEY, exit_code, run_cycle
from tests.conftest import TEST_URL
from tests.helpers import FIXTURE_NOW, feed_bytes, freeze_app_clock, make_source


class ConceptEmbedder:
    """Deterministic stand-in for the multilingual model: same event, any language, same vector.
    It tests the pipeline wiring; cross-lingual quality is what `pytest -m ml` is for."""

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), EMBEDDING_DIM), dtype=np.float32)
        for i, t in enumerate(texts):
            quake = "earthquake" in t.lower() or "terremoto" in t.lower()
            out[i, 0 if quake else 1] = 1.0
        return out


class FakeProvider:
    """Cites the first article id it is shown, like a well-behaved model."""

    def __init__(self, fail: Exception | None = None) -> None:
        self.calls = 0
        self.fail = fail

    def generate(self, prompt: str) -> str:
        self.calls += 1
        if self.fail:
            raise self.fail
        first = int(re.search(r"\[(\d+)\]", prompt).group(1))  # type: ignore[union-attr]
        return json.dumps(
            {"claims": [{"text": "An earthquake hit the coast.", "article_ids": [first]}]}
        )


@pytest.fixture(autouse=True)
def concept_embedder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(cluster._cache, "concept", ConceptEmbedder())
    monkeypatch.setenv("NOW_EMBEDDER", "concept")


@pytest.fixture(autouse=True)
def frozen_app_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_app_clock(monkeypatch)


FEEDS = {"a.example": "wire_a.xml", "b.example": "wire_b.xml", "c.example": "es_c.xml"}


class Web:
    def __init__(self, down: set[str] | None = None, feeds: dict[str, str] | None = None) -> None:
        self.hits: list[str] = []
        self.down = down or set()
        self.feeds = feeds or FEEDS

    def client(self) -> httpx.Client:
        def handler(req: httpx.Request) -> httpx.Response:
            self.hits.append(req.url.host)
            if req.url.host in self.down:
                return httpx.Response(500)
            return httpx.Response(200, content=feed_bytes(self.feeds[req.url.host]))

        return httpx.Client(transport=httpx.MockTransport(handler))


def settings_for(tmp_path: Path, entries: list[SourceEntry]) -> Settings:
    path = tmp_path / "sources.yaml"
    path.write_text(
        yaml.safe_dump({"sources": [e.model_dump(mode="json", exclude_none=True) for e in entries]})
    )
    return Settings(database_url=TEST_URL, sources_path=path, domain_interval_s=0.0)


def three_sources() -> list[SourceEntry]:
    return [
        make_source(id="a", feed_url="https://a.example/rss.xml", language="en"),
        make_source(id="b", feed_url="https://b.example/rss.xml", language="en"),
        make_source(id="c", feed_url="https://c.example/rss.xml", language="es", country="CL"),
    ]


def test_cycle_from_feed_fixtures_to_enriched_story(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    settings, web, provider = settings_for(tmp_path, three_sources()), Web(), FakeProvider()
    report = run_cycle(settings, web.client(), provider)
    assert (report.fetched, report.new_articles, report.new_stories) == (3, 3, 1)
    assert report.enriched == 1 and report.errors == []

    arts = session.scalars(select(Article)).all()
    assert len({a.story_id for a in arts}) == 1
    rows = [
        ArticleRow(
            a.id, a.source_id, a.title, a.extract, a.published_at, a.agency, a.syndication_key
        )
        for a in arts
    ]
    assert independent_source_count(rows) == 2  # one Reuters wire (a, b) + one own report (c)

    story = session.scalars(select(Story)).one()
    assert story.topic_score is not None  # the topics stage ran between cluster and enrich

    summary = session.scalars(select(StorySummary)).one()
    claims = summary.summary_json["claims"]
    assert claims and all(c["supported"] for c in claims)
    assert all(set(c["article_ids"]) <= {a.id for a in arts} for c in claims)

    again = run_cycle(settings, Web().client(), provider)
    assert (again.new_articles, again.new_stories, again.enriched) == (0, 0, 0)
    assert provider.calls == 1  # the second cycle hit the summary cache


def test_the_topics_stage_gets_the_stories_the_clustering_wrote(
    tmp_path: Path, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task 29: the centroids are handed from one stage to the next, not read back."""
    seen: list[dict[int, np.ndarray] | None] = []

    def spy(
        sess: Session, *args: object, only: dict[int, np.ndarray] | None = None, **kw: object
    ) -> int:
        seen.append(None if only is None else dict(only))
        return 0

    monkeypatch.setattr("now.worker.classify_recent", spy)
    settings, web = settings_for(tmp_path, three_sources()), Web()
    run_cycle(settings, web.client(), FakeProvider())
    story = session.scalars(select(Story)).one()
    assert len(seen) == 1 and seen[0] is not None and set(seen[0]) == {story.id}


def test_cycle_survives_failing_feed_and_llm_error(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    settings = settings_for(tmp_path, three_sources())
    report = run_cycle(settings, Web(down={"c.example"}).client(), FakeProvider(ValueError("bad")))
    assert (report.fetched, report.new_articles, report.new_stories, report.enriched) == (
        2,
        2,
        1,
        0,
    )
    assert len(report.errors) == 2
    assert any("c" in e for e in report.errors) and any("enrich" in e for e in report.errors)
    assert report.enrich_attempted == 1  # the denominator of the exit policy (worker.exit_code)
    # the next cycle retries the summary even though there are no new articles
    retry = run_cycle(settings, Web(down={"c.example"}).client(), FakeProvider())
    assert retry.enriched == 1


def test_cycle_ingests_opml_sources_without_inventing_a_profile(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    session.add(
        Source(
            id="opml-x",
            name="Imported",
            feed_url="https://a.example/rss.xml",
            access_policy="link_only",
        )
    )
    session.commit()
    run_cycle(settings_for(tmp_path, []), Web().client(), FakeProvider())
    session.expire_all()
    row = session.get(Source, "opml-x")
    assert row is not None and (row.type, row.country, row.language) == (None, None, None)
    assert session.scalar(select(func.count()).select_from(Article)) == 1


def test_overlapping_cycle_is_refused(tmp_path: Path, engine: Engine, session: Session) -> None:
    web = Web()
    with engine.connect() as other:
        other.execute(text("SELECT pg_advisory_lock(:k)"), {"k": CYCLE_LOCK_KEY})
        report = run_cycle(settings_for(tmp_path, three_sources()), web.client(), FakeProvider())
        other.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CYCLE_LOCK_KEY})
    assert report.errors == ["another cycle is running"]
    assert web.hits == [] and session.scalar(select(func.count()).select_from(Story)) == 0


def test_cycle_flags_a_total_outage_but_not_a_single_failing_feed(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    settings = settings_for(tmp_path, three_sources())
    outage = run_cycle(
        settings, Web(down={"a.example", "b.example", "c.example"}).client(), FakeProvider()
    )
    assert "all feeds failed" in outage.errors
    partial = run_cycle(settings, Web(down={"c.example"}).client(), FakeProvider())
    assert "all feeds failed" not in partial.errors


class Tick:
    """A clock that moves one second every time it is read: the cycle's deadline can then be crossed
    on purpose, without sleeping."""

    def __init__(self, step: float = 1.0) -> None:
        self.now = 0.0
        self.step = step

    def __call__(self) -> float:
        self.now += self.step
        return self.now


def test_the_report_says_how_long_each_stage_took(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    report = run_cycle(settings_for(tmp_path, three_sources()), Web().client(), FakeProvider())
    assert list(report.timings) == [
        "ingest",
        "normalize",
        "embed",
        "cluster",
        "topics",
        "enrich",
        "retention",
    ]
    assert all(isinstance(v, float) and v >= 0 for v in report.timings.values())
    assert report.skipped == []
    assert json.loads(json.dumps(asdict(report)))["timings"].keys() == report.timings.keys()


def test_a_cycle_past_its_deadline_reports_what_it_left_and_the_next_one_finishes_it(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    settings = settings_for(tmp_path, three_sources())
    late = replace(settings, cycle_deadline_s=1000.0)
    provider = FakeProvider()
    # every read of the clock is 100 s later: ingest, normalize and embed are over 1000 s in
    report = run_cycle(late, Web().client(), provider, clock=Tick(step=100.0))
    # ingest, normalize and embed always run: they are bounded and everything after depends on them
    assert (report.fetched, report.new_articles) == (3, 3)
    assert report.new_stories == 0 and report.enriched == 0 and provider.calls == 0
    assert report.skipped == [
        "cluster: 3 articles left for the next cycle",
        "topics: deadline passed, not started",
        "enrich: deadline passed, not started",
        "retention: deadline passed, not started",
    ]
    assert report.errors == [] and exit_code(report) == 0  # running late is not a failure
    assert list(report.timings) == ["ingest", "normalize", "embed", "cluster"]
    assert session.scalars(select(func.count()).select_from(Story)).one() == 0
    assert session.scalars(select(func.count()).select_from(Article)).one() == 3

    done = run_cycle(settings, Web().client(), provider)  # the next cycle, on time
    assert (done.new_stories, done.enriched, done.skipped, done.errors) == (1, 1, [], [])
    assert session.scalars(select(Article).where(Article.story_id.is_(None))).all() == []


def test_the_deadline_stops_the_summaries_between_two_stories(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    # two stories to summarise: the quake (3 articles, first) and the rates (2 articles, second)
    entries = [
        *three_sources(),
        make_source(id="d", feed_url="https://d.example/rss.xml", language="en"),
    ]
    web = Web(feeds={**FEEDS, "d.example": "markets_d.xml"})
    settings = replace(settings_for(tmp_path, entries), cycle_deadline_s=1000.0)
    clock = Tick()
    provider = FakeProvider()
    original = provider.generate

    def slow_first_summary(prompt: str) -> str:
        clock.now += 5000  # the first summary "takes" so long that the deadline has passed after it
        return original(prompt)

    provider.generate = slow_first_summary  # type: ignore[method-assign]
    report = run_cycle(settings, web.client(), provider, clock=clock)
    # SNT-9: only the stories tried count for the exit policy, not the ones the deadline left
    assert (report.new_stories, report.enrich_attempted, report.enriched) == (2, 1, 1)
    assert provider.calls == 1  # the second story was not tried
    assert report.skipped == [
        "enrich: 1 of 2 stories not tried",
        "retention: deadline passed, not started",
    ]
    assert report.errors == [] and exit_code(report) == 0
    done = run_cycle(
        settings, web.client(), provider
    )  # next cycle: the cache holds the first, the second is summarised
    assert (done.enriched, done.skipped) == (1, [])
    assert session.scalars(select(func.count()).select_from(StorySummary)).one() == 2


def test_the_clustering_stops_before_the_deadline_to_leave_time_for_the_summaries(
    tmp_path: Path, engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from now import worker

    settings = replace(settings_for(tmp_path, three_sources()), cycle_deadline_s=1000.0)
    clock = Tick(step=0.0)
    real = worker.assign_pending

    def clustering_starts_late(*args, **kwargs):  # type: ignore[no-untyped-def]
        clock.now = (
            900.0  # 100 s before the deadline: inside the reserve kept for topics and summaries
        )
        return real(*args, **kwargs)

    monkeypatch.setattr(worker, "assign_pending", clustering_starts_late)
    report = run_cycle(settings, Web().client(), FakeProvider(), clock=clock)
    assert worker.CLUSTER_RESERVE_S > 100
    assert report.new_stories == 0
    assert report.skipped[0] == "cluster: 3 articles left for the next cycle"


# ---------------------------------------------------------------- Task 24: retention stage


def _old_story(session: Session) -> int:
    from datetime import timedelta

    from now.ingest import ensure_source
    from now.models import Article, Story

    ensure_source(session, three_sources()[0])
    st = Story(
        article_count=1,
        last_published_at=FIXTURE_NOW - timedelta(days=20),
        first_published_at=FIXTURE_NOW - timedelta(days=20),
    )
    session.add(st)
    session.flush()
    session.add(
        Article(
            source_id="a",
            canonical_url="https://old.example/1",
            title="old",
            extract="",
            published_at=FIXTURE_NOW - timedelta(days=20),
            story_id=st.id,
        )
    )
    session.commit()
    return st.id


def test_the_retention_stage_only_counts_by_default(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    from now.models import Story

    old = _old_story(session)
    report = run_cycle(settings_for(tmp_path, three_sources()), Web().client(), FakeProvider())
    assert report.errors == [] and "retention" in report.timings
    assert report.retention == {
        "stories": 1,
        "articles": 1,
        "raw_items": 0,
        "expired_stories": 1,
        "expired_articles": 1,
    }
    assert session.get(Story, old) is not None  # counted, not deleted


def test_the_retention_stage_deletes_when_asked(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    from dataclasses import replace

    from now.models import Story

    old = _old_story(session)
    settings = replace(settings_for(tmp_path, three_sources()), prune_mode="delete")
    report = run_cycle(settings, Web().client(), FakeProvider())
    assert report.errors == [] and report.retention["stories"] == 1
    session.expire_all()
    assert session.get(Story, old) is None


def test_the_retention_stage_can_be_turned_off(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    from dataclasses import replace

    old = _old_story(session)
    settings = replace(settings_for(tmp_path, three_sources()), prune_mode="off")
    report = run_cycle(settings, Web().client(), FakeProvider())
    assert "retention" not in report.timings and report.retention == {}
    from now.models import Story

    assert session.get(Story, old) is not None


def test_the_retention_stage_is_skipped_once_the_deadline_has_passed(
    tmp_path: Path, engine: Engine, session: Session
) -> None:
    from dataclasses import replace

    _old_story(session)
    settings = replace(
        settings_for(tmp_path, three_sources()), prune_mode="delete", cycle_deadline_s=1000.0
    )
    report = run_cycle(settings, Web().client(), FakeProvider(), clock=Tick(step=100.0))
    assert "retention" not in report.timings
    assert any(s.startswith("retention:") for s in report.skipped) or report.retention == {}


def test_retention_leaves_loose_articles_alone_when_embedding_failed(
    tmp_path: Path, engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OPUS-3: an old article with no story is waiting for the next cycle, not abandoned."""
    from dataclasses import replace
    from datetime import timedelta

    from now.ingest import ensure_source
    from now.models import Article

    ensure_source(session, three_sources()[0])
    session.add(
        Article(
            source_id="a",
            canonical_url="https://a.example/waiting",
            title="waiting",
            extract="",
            published_at=FIXTURE_NOW - timedelta(days=20),
        )
    )
    session.commit()

    def broken(_session: object) -> int:
        raise RuntimeError("model unavailable")

    monkeypatch.setattr("now.worker.embed_pending", broken)
    settings = replace(settings_for(tmp_path, three_sources()), prune_mode="delete")
    report = run_cycle(settings, Web().client(), FakeProvider())
    assert any(e.startswith("stage embed") for e in report.errors)
    session.expire_all()
    assert (
        session.query(Article).filter(Article.canonical_url == "https://a.example/waiting").count()
        == 1
    )
    assert report.retention["articles"] == 0


@pytest.mark.parametrize("why", ["every feed down", "no recent article"])
def test_retention_holds_when_nothing_is_coming_in(
    tmp_path: Path, engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch, why: str
) -> None:
    from dataclasses import replace

    from now.models import Story

    old = _old_story(session)
    web = Web(down={"a.example", "b.example", "c.example"}) if why == "every feed down" else Web()
    if why == "no recent article":  # e.g. the runner's clock is a year ahead
        from datetime import timedelta

        from now import worker
        from tests.helpers import FrozenDatetime

        class NextYear(FrozenDatetime):
            @classmethod
            def now(cls, tz: object = None) -> "NextYear":
                moment = FIXTURE_NOW + timedelta(days=365)
                return cls.fromtimestamp(moment.timestamp(), tz)  # type: ignore[arg-type]

        monkeypatch.setattr(worker, "datetime", NextYear)
    settings = replace(settings_for(tmp_path, three_sources()), prune_mode="delete")
    report = run_cycle(settings, web.client(), FakeProvider())
    assert any(s.startswith("retention: nothing deleted") for s in report.skipped)
    session.expire_all()
    assert session.get(Story, old) is not None


def test_an_imported_section_feed_keeps_its_outlet(session: Session) -> None:
    from now import worker
    from now.ingest import ensure_source

    ensure_source(session, make_source("gone-main", "https://a.example/1"))
    ensure_source(session, make_source("gone-sport", "https://a.example/2", outlet="gone-main"))
    session.commit()
    got = {e.id: e.outlet for e in worker._db_only_sources(session, set())}
    assert got["gone-sport"] == "gone-main"


# ---------------------------------------------------------------- Task 30


def test_a_cycle_hands_the_new_vectors_to_the_cluster_stage_and_reports_notes(
    tmp_path: Path, engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from now import worker

    seen: dict[str, object] = {}
    real = worker.assign_pending

    def spy(session: Session, **kwargs: object) -> int:
        seen.update(kwargs)
        notes = kwargs["notes"]
        assert isinstance(notes, list)
        notes.append("cluster: spy")
        return real(session, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(worker, "assign_pending", spy)
    report = run_cycle(settings_for(tmp_path, three_sources()), Web().client(), FakeProvider())
    embeddings = seen["embeddings"]
    assert isinstance(embeddings, dict) and len(embeddings) == report.new_articles > 0
    assert report.notes == ["cluster: spy"]
    assert json.loads(json.dumps(asdict(report)))["notes"] == ["cluster: spy"]


def _with_publish(settings: Settings, **more: object) -> Settings:
    from tests.test_publish import SECRET

    return replace(settings, d1_account="acc", d1_database="db", d1_token=SECRET, **more)  # type: ignore[arg-type]


def test_the_publish_stage_writes_the_snapshots_and_waits_until_the_next_one_is_due(
    tmp_path: Path, engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task 33: off without D1 values; with them, a cycle ends by copying what the API would say
    into D1, and a cycle that runs before `publish_every_min` has passed leaves it alone."""
    from now import worker
    from tests.test_publish import FakeD1

    fake = FakeD1()
    monkeypatch.setattr(worker, "D1", lambda *_a, **_k: fake.d1())
    base = settings_for(tmp_path, three_sources())
    off = run_cycle(base, Web().client(), FakeProvider())
    assert "publish" not in off.timings and not fake.rows

    on = _with_publish(base)
    first = run_cycle(on, Web().client(), FakeProvider())
    assert first.errors == [] and first.published["written"] > 0
    assert "list:digest:world:trend" in fake.rows and "sources" in fake.rows
    # last stage: a slow publish cannot push retention out of the cycle
    assert list(first.timings)[-2:] == ["retention", "publish"]

    soon = run_cycle(on, Web().client(), FakeProvider())
    assert soon.published == {} and soon.errors == []

    always = run_cycle(_with_publish(base, publish_every_min=0.0), Web().client(), FakeProvider())
    assert always.published["written"] == 0 and always.published["unchanged"] > 0


def test_a_d1_failure_turns_the_cycle_red_without_losing_the_rest(
    tmp_path: Path, engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from now import worker
    from tests.test_publish import FakeD1

    fake = FakeD1()
    fake.fail = True
    monkeypatch.setattr(worker, "D1", lambda *_a, **_k: fake.d1())
    report = run_cycle(
        _with_publish(settings_for(tmp_path, three_sources())), Web().client(), FakeProvider()
    )
    assert report.errors == ["stage publish: PublishError"]
    assert report.new_articles > 0 and report.enriched > 0  # what came before is stored
    assert exit_code(report) == 1
