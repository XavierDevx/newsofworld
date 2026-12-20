"""Task 33: the publish stage copies the API's answers into D1 and only touches what changed."""

import json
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
from now.publish import D1, META_KEY, PublishError, build_snapshots, due, publish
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
        sql = json.loads(request.content)["sql"]
        params = json.loads(request.content)["params"]
        results: list[dict[str, Any]] = []
        if sql.startswith("CREATE TABLE"):
            pass
        elif sql.startswith("SELECT key, hash"):
            results = [{"key": k, "hash": v[1]} for k, v in self.rows.items()]
        elif sql.startswith("SELECT updated_at"):
            results = [{"updated_at": self.rows[params[0]][2]}] if params[0] in self.rows else []
        elif sql.startswith("INSERT INTO snapshots"):
            key, body, digest, stamp = params
            self.rows[key] = (body, digest, stamp)
        elif sql.startswith("DELETE FROM snapshots"):
            for key in params:
                self.rows.pop(key, None)
        else:  # pragma: no cover - a statement the module should not send
            raise AssertionError(sql)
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
    for view, path in (("digest", "/digest"), ("stories", "/stories")):
        for sort in ("trend", "recent"):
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
    # every section and both sorts of both views are there, even when empty
    assert len([k for k in snaps if k.startswith("list:")]) == 2 * 7 * 2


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


def test_pages_nobody_lists_any_more_are_deleted(engine: Engine, session: Session) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    publish(engine, reg, fake.d1(), NOW)
    stories_before = {k for k in fake.rows if k.startswith("story:")}
    # a week later nothing is in any window: every story page goes, lists and sources stay
    result = publish(engine, reg, fake.d1(), NOW + timedelta(days=30))
    assert result.deleted == len(stories_before)
    assert not {k for k in fake.rows if k.startswith("story:")}
    assert "sources" in fake.rows and META_KEY in fake.rows


def test_due_follows_the_stamp(engine: Engine, session: Session) -> None:
    _, reg = _world(engine, session)
    fake = FakeD1()
    assert due(fake.d1(), NOW, 60)  # nothing published yet
    publish(engine, reg, fake.d1(), NOW)
    assert not due(fake.d1(), NOW + timedelta(minutes=59), 60)
    assert due(fake.d1(), NOW + timedelta(minutes=60), 60)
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
    assert Settings.from_env(empty).publish_every_min == 60.0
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
