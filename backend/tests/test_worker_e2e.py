import json
import re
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
from now.worker import CYCLE_LOCK_KEY, run_cycle
from tests.conftest import TEST_URL
from tests.helpers import feed_bytes, make_source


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
