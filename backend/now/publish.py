"""Publish stage (Task 33, design A): the public site reads snapshots, not the database.

At the end of a cycle the worker asks the API code itself for every list the front end shows and
for the story pages behind them, and stores the JSON in Cloudflare D1 (key, body, hash). A small
Cloudflare Worker serves those rows under the same paths as the API, so visitors never touch
Neon. The snapshots go to a database, never to git: they carry titles and extracts of third
parties, like the API answers they copy.

Only rows whose content changed are written; rows no list or page refers to any more are
deleted; the `meta:published` row is written last and says when the snapshot was complete.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, get_args

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from now.api import SOURCES_PAGE_MAX, Section, SummaryLang, create_app, public_summary
from now.models import StorySummary as StorySummaryRow
from now.registry import SourceEntry

log = logging.getLogger("now.publish")

SECTIONS: tuple[str, ...] = get_args(Section)
# (path, sorts) the front end really asks for: the digest in both orders ("latest" is
# `/digest?sort=recent`), the week list only by trend (frontend/src/api.ts listPath)
LIST_VIEWS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("digest", "/digest", ("trend", "recent")),
    ("stories", "/stories", ("trend",)),
)
# a snapshot is due this many minutes before `every_min` has passed: the stamp is the time the
# stage ran, which drifts with the stages before it, and an hourly cadence must not become two
CADENCE_SLACK_MIN = 15.0
# D1 refuses rows over 2 MB; a body near that is skipped with a warning instead of failing the run
MAX_BODY_BYTES = 1_500_000
# what this stage owns in D1: only these keys are ever deleted as stale
OWNED = ("story:", "list:", "sources")
LANGS: tuple[SummaryLang, ...] = ("en", "es")
META_KEY = "meta:published"
D1_URL = "https://api.cloudflare.com/client/v4/accounts/{account}/d1/database/{database}/query"
DELETE_CHUNK = 50  # D1 allows 100 bound parameters per statement
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS snapshots ("
    "key TEXT PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL, updated_at TEXT NOT NULL)"
)


class PublishError(Exception):
    """A failure talking to D1. The message never carries the token, the URL or the response."""


@dataclass(frozen=True)
class PublishResult:
    written: int = 0
    unchanged: int = 0
    deleted: int = 0
    stories: int = 0
    partial: bool = False
    oversized: int = 0  # rows over MAX_BODY_BYTES: not written, D1 keeps the old copy


class D1:
    """The part of Cloudflare's D1 REST API this stage needs: one statement per request."""

    def __init__(self, account: str, database: str, token: str, client: httpx.Client) -> None:
        self._url = D1_URL.format(account=account, database=database)
        self._token = token
        self._client = client

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        try:
            resp = self._client.post(
                self._url,
                headers={"Authorization": f"Bearer {self._token}"},
                json={"sql": sql, "params": list(params)},
            )
            data = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise PublishError(f"D1 request failed: {type(exc).__name__}") from None
        if resp.status_code != 200 or not data.get("success"):
            raise PublishError(f"D1 refused the statement (HTTP {resp.status_code})")
        results = data.get("result") or [{}]
        return list(results[0].get("results") or [])


def _dump(body: Any) -> str:
    # stable text: the same content always hashes the same, so unchanged rows are not rewritten
    return json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _without_score(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _without_score(v) for k, v in node.items() if k != "score"}
    if isinstance(node, list):
        return [_without_score(v) for v in node]
    return node


def _digest(text: str) -> str:
    """The hash of a row ignores `score`: it decays with the clock, so it changes in every story
    every cycle, and the front end does not show it. What a reader sees (the order of a list,
    its members, the summaries) does change the hash. A row is rewritten, with its score, when
    something else in it changed."""
    try:
        text = _dump(_without_score(json.loads(text)))
    except ValueError:  # the stamp row is plain text
        pass
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_snapshots(engine: Engine, registry: list[SourceEntry], at: datetime) -> dict[str, str]:
    """key -> JSON text. The lists and pages are the API's own answers, so the front end cannot
    tell a snapshot from the live API. Story pages come first in the dict (they are written
    first): a list never points to a page that is not there yet."""
    http = httpx.Client()  # the API's reader mode client: never used here, closed below
    app = create_app(engine, registry, now=lambda: at, cache_ttl_s=0.0, client=http)
    out: dict[str, str] = {}
    lists: dict[str, dict[str, Any]] = {}
    with TestClient(app) as api:
        for view, path, sorts in LIST_VIEWS:
            for section in SECTIONS:
                for sort in sorts:
                    resp = api.get(path, params={"section": section, "sort": sort})
                    resp.raise_for_status()
                    lists[f"list:{view}:{section}:{sort}"] = resp.json()
        listed: dict[int, dict[str, Any]] = {}
        for body in lists.values():
            for story in body["stories"]:
                listed.setdefault(story["id"], story)
        details: dict[int, dict[str, Any]] = {}
        for story_id in sorted(listed):
            resp = api.get(f"/stories/{story_id}")
            if resp.status_code == 404:  # a story deleted since the list was read just drops out
                continue
            resp.raise_for_status()  # anything else is a fault, not a vanished story
            details[story_id] = resp.json()
        summaries = _raw_summaries(engine, list(details))
        for story_id, detail in details.items():
            out[f"story:{story_id}:en"] = _dump(detail)
            # the same page in Spanish: only the summary changes, and its text is already in the
            # row, so no second read of the articles
            es = dict(detail)
            es["summary"] = public_summary(summaries.get(story_id), "es")
            out[f"story:{story_id}:es"] = _dump(es)
        source_rows: list[dict[str, Any]] = []
        total = 0
        while True:
            resp = api.get(
                "/sources", params={"limit": SOURCES_PAGE_MAX, "offset": len(source_rows)}
            )
            resp.raise_for_status()
            page = resp.json()
            total = page["total"]
            source_rows += page["sources"]
            if not page["sources"] or len(source_rows) >= total:
                break
    http.close()
    out["sources"] = _dump({"sources": source_rows, "total": total})
    for key, body in lists.items():
        # a card in a list can point to a story page that vanished between the two reads: the
        # front end already handles a 404 on a story, so the list keeps the card
        out[key] = _dump(body)
    return out


def _raw_summaries(engine: Engine, ids: list[int]) -> dict[int, dict[str, Any]]:
    if not ids:
        return {}
    with Session(engine) as session:
        return {
            r.story_id: r.summary_json
            for r in session.scalars(
                select(StorySummaryRow).where(StorySummaryRow.story_id.in_(ids))
            )
        }


def last_published(d1: D1) -> datetime | None:
    rows = d1.query("SELECT updated_at FROM snapshots WHERE key = ?", (META_KEY,))
    if not rows:
        return None
    try:
        return datetime.fromisoformat(rows[0]["updated_at"])
    except (KeyError, ValueError):
        return None


def due(d1: D1, now: datetime, every_min: float) -> bool:
    """True when the last complete snapshot is `every_min` minutes old, give or take the slack (or
    none exists)."""
    done = last_published(d1)
    wait = max(every_min - CADENCE_SLACK_MIN, 0.0)
    return done is None or now - done >= timedelta(minutes=wait)


def _upsert(d1: D1, key: str, body: str, digest: str, stamp: str) -> None:
    d1.query(
        "INSERT INTO snapshots (key, body, hash, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET body = excluded.body, hash = excluded.hash, "
        "updated_at = excluded.updated_at",
        (key, body, digest, stamp),
    )


def publish(
    engine: Engine,
    registry: list[SourceEntry],
    d1: D1,
    at: datetime | None = None,
    stop: Callable[[], bool] | None = None,
) -> PublishResult:
    """Build the snapshots and bring D1 to them. D1 is asked first (schema and known hashes): a
    dead D1 costs no read of the database, so a persistent failure cannot burn the transfer
    allowance one retry at a time. `stop()` is checked before each write: when it says so the run
    ends `partial` without deleting anything or stamping, so the next cycle goes on from there
    (the hashes make what was already written free)."""
    at = at or datetime.now(UTC)
    d1.query(SCHEMA)
    known = {r["key"]: r["hash"] for r in d1.query("SELECT key, hash FROM snapshots")}
    snapshots = build_snapshots(engine, registry, at)
    stamp = at.isoformat()
    written = unchanged = oversized = 0
    for key, body in snapshots.items():
        digest = _digest(body)
        if known.get(key) == digest:
            unchanged += 1
            continue
        if len(body.encode("utf-8")) > MAX_BODY_BYTES:
            log.warning("publish: %s is over the D1 row limit, skipped", key.split(":")[0])
            oversized += 1
            continue
        if stop is not None and stop():
            log.warning("publish: stopped at the deadline after %d writes", written)
            return PublishResult(written, unchanged, 0, 0, partial=True, oversized=oversized)
        _upsert(d1, key, body, digest, stamp)
        written += 1
    stale = sorted(k for k in known if k not in snapshots and k.startswith(OWNED))
    for i in range(0, len(stale), DELETE_CHUNK):
        chunk = stale[i : i + DELETE_CHUNK]
        marks = ",".join("?" for _ in chunk)
        d1.query(f"DELETE FROM snapshots WHERE key IN ({marks})", tuple(chunk))
    _upsert(d1, META_KEY, stamp, _digest(stamp), stamp)
    stories = sum(1 for k in snapshots if k.startswith("story:") and k.endswith(":en"))
    log.info("publish: %d written, %d unchanged, %d deleted", written, unchanged, len(stale))
    return PublishResult(written, unchanged, len(stale), stories, oversized=oversized)
