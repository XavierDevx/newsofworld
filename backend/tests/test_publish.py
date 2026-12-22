"""Task 33: the publish stage copies the API's answers into D1 and only touches what changed."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from now.api import create_app
from now.config import Settings
from now.models import StorySummary
from now.publish import D1, META_KEY, SCHEMA, PublishError, build_snapshots, due, publish
from now.purge import purge_sources
from tests.test_api import NOW, seed_story, setup

SECRET = "tok-very-secret-123"


class FakeD1:
    """Just enough of D1's REST API for the statements publish.py sends, over an in-memory table."""

    def __init__(self) -> None:
        self.rows: dict[str, tuple[str, str, str]] = {}  # key -> (body, hash, updated_at)
        self.requests = 0
        self.fail = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        assert request.headers["Authorization"] == f"Bearer {SECRET}"
        if self.fail:
            return httpx.Response(500, json={"success": False, "errors": [{"message": SECRET}]})
        payload = json.loads(request.content)
        # the statements run on a real SQLite, the engine D1 is built on
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute(SCHEMA)
        db.executemany(
            "INSERT INTO snapshots VALUES (?, ?, ?, ?)", [(k, *v) for k, v in self.rows.items()]
        )
        results = [dict(r) for r in db.execute(payload["sql"], payload["params"]).fetchall()]
        self.rows = {r[0]: (r[1], r[2], r[3]) for r in db.execute("SELECT * FROM snapshots")}
        db.close()
        return httpx.Response(200, json={"success": True, "result": [{"results": results}]})

    def d1(self) -> D1:
        return D1("acc", "db", SECRET, httpx.Client(transport=httpx.MockTransport(self.handle)))


def _world(engine: Engine, session: Session) -> tuple[TestClient, list[Any]]:
    client, reg = setup(session, engine)
    seed_story(session, 3, ["gb-a", "cl-a"], tag="big")
    seed_story(session, 1, ["gb-a"], tag="one")
    return client, reg


def test_the_snapshot_holds_exactly_what_the_api_answers(engine: Engine, session: Session) -> None:
    _, reg = _world(engine, session)
    snaps = build_snapshots(engine, reg, NOW)
    live = TestClient(create_app(engine, reg, now=lambda: NOW))
    for view, path, sorts in (
        ("digest", "/digest", ("trend", "recent")),
        ("stories", "/stories", ("trend",)),
    ):
        for sort in sorts:
            body = json.loads(snaps[f"list:{view}:world:{sort}"])
            assert body == live.get(path, params={"section": "world", "sort": sort}).json()
            assert len(body["stories"]) == 2
    ids = [s["id"] for s in json.loads(snaps["list:digest:world:trend"])["stories"]]
    for story_id in ids:
        assert json.loads(snaps[f"story:{story_id}:en"]) == live.get(f"/stories/{story_id}").json()
    assert json.loads(snaps["sources"]) == {
        "sources": live.get("/sources", params={"limit": 500}).json()["sources"],
        "total": live.get("/sources").json()["total"],
    }
    # the lists the front end asks for, every section, even when empty: the digest in both orders,
    # the week list by trend only (nobody asks for `/stories?sort=recent`)
    assert len([k for k in snaps if k.startswith("list:")]) == 7 * 2 + 7
    assert not any(k.startswith("list:stories:") and k.endswith(":recent") for k in snaps)


def test_the_spanish_page_differs_from_the_english_one_only_in_the_summary(
    engine: Engine, session: Session
) -> None:
    _, reg = _world(engine, session)
    story = seed_story(session, 2, ["gb-a", "cl-a"], tag="sum")
    session.add(
        StorySummary(
            story_id=story.id,
            content_hash="h",
            summary_json={
                "claims": [{"text": "hello", "article_ids": [1]}],
                "translations": {"es": {"claims": [{"text": "hola", "article_ids": [1]}]}},
            },
        )
    )
    session.commit()
    snaps = build_snapshots(engine, reg, NOW)
    en = json.loads(snaps[f"story:{story.id}:en"])
    es = json.loads(snaps[f"story:{story.id}:es"])
    assert en["summary"]["lang"] == "en" and es["summary"]["lang"] == "es"
    assert es["summary"]["claims"][0]["text"] == "hola"
    assert {k: v for k, v in en.items() if k != "summary"} == {
        k: v for k, v in es.items() if k != "summary"
    }
    live_es = TestClient(create_app(engine, reg, now=lambda: NOW)).get(
        f"/stories/{story.id}", params={"lang": "es"}
    )
    assert es == live_es.json()


def test_a_second_publish_writes_nothing_but_the_stamp(engine: Engine, session: Session) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    first = publish(engine, reg, fake.d1(), NOW)
    assert first.written > 0 and first.unchanged == 0 and first.stories == 2
    again = publish(engine, reg, fake.d1(), NOW + timedelta(hours=1))
    assert again.written == 0 and again.unchanged == first.written and again.deleted == 0
    assert fake.rows[META_KEY][2] == (NOW + timedelta(hours=1)).isoformat()


def test_a_changed_story_rewrites_its_pages_and_the_lists_that_show_it(
    engine: Engine, session: Session
) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    publish(engine, reg, fake.d1(), NOW)
    before = {k: v[1] for k, v in fake.rows.items()}
    seed_story(session, 2, ["gb-a", "cl-a"], tag="new")
    publish(engine, reg, fake.d1(), NOW)
    changed = {k for k, v in fake.rows.items() if before.get(k) != v[1]}
    assert any(k.startswith("story:") for k in changed)  # the new story's pages
    assert "list:digest:world:trend" in changed
    assert "sources" not in changed


def _pages(fake: FakeD1) -> set[str]:
    return {k for k in fake.rows if k.startswith("story:")}


def test_a_page_nobody_lists_is_kept_for_seven_days_after_it_dropped_out(
    engine: Engine, session: Session
) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    publish(engine, reg, fake.d1(), NOW)
    pages = _pages(fake)
    bodies = {k: fake.rows[k][0] for k in pages}
    # listed and unchanged for weeks would leave an old `updated_at`: the keep time counts from
    # the publish that no longer listed the page, not from its last write
    dropped = NOW + timedelta(days=30)
    assert publish(engine, reg, fake.d1(), dropped).deleted == 0
    assert _pages(fake) == pages and {k: fake.rows[k][0] for k in pages} == bodies
    later = publish(engine, reg, fake.d1(), dropped + timedelta(days=6, hours=23))
    assert later.deleted == 0 and _pages(fake) == pages
    end = publish(engine, reg, fake.d1(), dropped + timedelta(days=7, hours=1))
    assert end.deleted == len(pages) and not _pages(fake)
    assert "sources" in fake.rows and META_KEY in fake.rows


def test_a_page_listed_again_is_no_longer_counting_down(engine: Engine, session: Session) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    publish(engine, reg, fake.d1(), NOW)
    pages = _pages(fake)
    publish(engine, reg, fake.d1(), NOW + timedelta(days=30))
    back = publish(engine, reg, fake.d1(), NOW)
    assert back.written >= len(pages)
    assert publish(engine, reg, fake.d1(), NOW + timedelta(days=60)).deleted == 0
    assert _pages(fake) == pages


@pytest.mark.parametrize("stopped", [False, True])
def test_a_purged_source_takes_its_pages_at_once(
    engine: Engine, session: Session, stopped: bool
) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    publish(engine, reg, fake.d1(), NOW)
    with_it = {k for k in _pages(fake) if '"id":"cl-a"' in fake.rows[k][0]}
    without = _pages(fake) - with_it
    assert with_it and without
    purge_sources(session, ["cl-a"], apply=True)
    # weeks later, so that no page is listed any more: the others are kept, these must not be
    result = publish(
        engine,
        [e for e in reg if e.id != "cl-a"],
        fake.d1(),
        NOW + timedelta(days=30),
        stop=lambda: stopped,
    )
    assert result.partial is stopped
    assert _pages(fake) == without and result.deleted == len(with_it)


def test_due_follows_the_stamp(engine: Engine, session: Session) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    assert due(fake.d1(), NOW, 60)  # nothing published yet
    publish(engine, reg, fake.d1(), NOW)
    # the stamp is when the stage ran, which drifts with the stages before it: 15 minutes of slack
    # keep an hourly cadence from becoming two hours
    assert not due(fake.d1(), NOW + timedelta(minutes=44), 60)
    assert due(fake.d1(), NOW + timedelta(minutes=45), 60)
    assert due(fake.d1(), NOW + timedelta(minutes=1), 0)


def test_a_d1_failure_says_so_without_the_token_or_the_answer() -> None:
    fake = FakeD1()
    fake.fail = True
    with pytest.raises(PublishError) as raised:
        fake.d1().query("SELECT 1")
    assert "HTTP 500" in str(raised.value)
    assert SECRET not in str(raised.value) and "acc" not in str(raised.value)


def test_a_network_error_names_the_class_only() -> None:
    def boom(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach https://api.cloudflare.com ... {SECRET}")

    d1 = D1("acc", "db", SECRET, httpx.Client(transport=httpx.MockTransport(boom)))
    with pytest.raises(PublishError) as raised:
        d1.query("SELECT 1")
    assert str(raised.value) == "D1 request failed: ConnectError"
    assert raised.value.__cause__ is None


def test_the_stage_is_on_only_with_the_three_d1_values() -> None:
    assert not Settings.from_env({}).publish_enabled
    # an unset GitHub secret arrives as an empty string
    empty = {
        "CLOUDFLARE_ACCOUNT_ID": "",
        "CLOUDFLARE_D1_DATABASE_ID": "",
        "CLOUDFLARE_D1_TOKEN": "",
        "NOW_PUBLISH_EVERY_MIN": "",
    }
    assert not Settings.from_env(empty).publish_enabled
    assert Settings.from_env(empty).publish_every_min == 90.0
    full = {
        "CLOUDFLARE_ACCOUNT_ID": "a",
        "CLOUDFLARE_D1_DATABASE_ID": "d",
        "CLOUDFLARE_D1_TOKEN": SECRET,
        "NOW_PUBLISH_EVERY_MIN": "180",
    }
    settings = Settings.from_env(full)
    assert settings.publish_enabled and settings.publish_every_min == 180.0
    assert SECRET not in repr(settings)
    partial = {k: v for k, v in full.items() if k != "CLOUDFLARE_D1_TOKEN"}
    assert not Settings.from_env(partial).publish_enabled
    with pytest.raises(ValueError):
        Settings.from_env({"NOW_PUBLISH_EVERY_MIN": "-1"})


def test_publish_stamp_uses_utc_isoformat() -> None:
    assert datetime.fromisoformat(NOW.isoformat()) == NOW.astimezone(UTC)


def test_story_pages_are_written_before_the_lists_that_point_to_them(
    engine: Engine, session: Session
) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    order: list[str] = []
    original = fake.handle

    def spy(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if payload["sql"].startswith("INSERT"):
            order.append(payload["params"][0])
        return original(request)

    d1 = D1("acc", "db", SECRET, httpx.Client(transport=httpx.MockTransport(spy)))
    publish(engine, reg, d1, NOW)
    assert order[-1] == META_KEY
    last_story = max(i for i, k in enumerate(order) if k.startswith("story:"))
    first_list = min(i for i, k in enumerate(order) if k.startswith("list:"))
    assert last_story < first_list


def test_a_failure_in_the_middle_leaves_no_stamp_and_the_next_run_finishes(
    engine: Engine, session: Session
) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    original = fake.handle
    inserts = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        if json.loads(request.content)["sql"].startswith("INSERT"):
            inserts["n"] += 1
            if inserts["n"] == 4:
                return httpx.Response(500, json={"success": False})
        return original(request)

    d1 = D1("acc", "db", SECRET, httpx.Client(transport=httpx.MockTransport(flaky)))
    with pytest.raises(PublishError):
        publish(engine, reg, d1, NOW)
    assert META_KEY not in fake.rows and len(fake.rows) == 3
    done = publish(engine, reg, fake.d1(), NOW)
    assert done.unchanged == 3 and META_KEY in fake.rows  # what was written is not written twice


def test_a_dead_d1_costs_no_read_of_the_database(engine: Engine, session: Session) -> None:
    """Every hourly retry of a failing publish must not pay a full read of Neon."""
    from sqlalchemy import event

    _, reg = _world(engine, session)
    fake = FakeD1()
    fake.fail = True
    seen: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def count(*args: Any) -> None:
        seen.append(args[2])

    with pytest.raises(PublishError):
        publish(engine, reg, fake.d1(), NOW)
    event.remove(engine, "before_cursor_execute", count)
    assert seen == []


def test_the_deadline_stops_the_writes_without_deleting_or_stamping(
    engine: Engine, session: Session
) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    fake.rows["story:999:en"] = ("old", "gone", "2026-01-01")  # a full run would delete it
    calls = {"n": 0}

    def stop() -> bool:
        calls["n"] += 1
        return calls["n"] > 2

    result = publish(engine, reg, fake.d1(), NOW, stop=stop)
    assert result.partial and result.written == 2 and result.deleted == 0
    assert META_KEY not in fake.rows and "story:999:en" in fake.rows


def test_more_than_one_chunk_of_stale_pages_is_deleted(engine: Engine, session: Session) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    for i in range(120):
        fake.rows[f"story:{9000 + i}:en"] = ("x", "gone", "2026-01-01")
    fake.rows["other:thing"] = ("kept", "h", "t")  # not a key this stage owns
    result = publish(engine, reg, fake.d1(), NOW)
    assert result.deleted == 120
    assert "other:thing" in fake.rows and not any(k.startswith("story:9") for k in fake.rows)


def test_a_story_page_that_fails_for_another_reason_than_vanishing_is_a_fault(
    engine: Engine, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 404 (deleted since the list was read) drops the page; a 500 must not delete the copy
    D1 already has by looking like a story that is gone."""
    _, reg = _world(engine, session)
    real_get = TestClient.get

    def broken(self: TestClient, url: str, **kw: Any) -> Any:
        if url.startswith("/stories/") and "section" not in kw.get("params", {}):
            return httpx.Response(500, request=httpx.Request("GET", "http://t" + url))
        return real_get(self, url, **kw)

    monkeypatch.setattr(TestClient, "get", broken)
    with pytest.raises(httpx.HTTPStatusError):
        build_snapshots(engine, reg, NOW)
