"""Public read API (FastAPI). Reads the DB; never calls an LLM and never stores article text."""

import hashlib
import hmac
import os
import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from now.config import Settings
from now.db import get_engine
from now.models import Article, Source, Story
from now.models import StorySummary as StorySummaryRow
from now.opml import parse_opml
from now.reader import ReaderFailed, ReaderRefused, fetch_reader
from now.registry import SourceEntry, load_registry
from now.trend import ArticleRow, build_stats, trend_score
from now.urls import canonicalize_url

DIGEST_HOURS = 24
DIGEST_MAX = 20
STORIES_HOURS = 24 * 7
STORIES_MAX = 50
OPML_MAX_BYTES = 1_000_000
OPML_MAX_FEEDS = 200
QUALITY_WEIGHT = {"high": 1.0, "medium": 0.7, "low": 0.4}


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def source_profile(source_id: str, row: Source | None, entry: SourceEntry | None) -> dict[str, Any]:
    """Descriptive editorial profile with provenance; deliberately no left-right score."""
    if entry is not None:
        return {**entry.model_dump(exclude={"feed_url", "license_url"}), "profile_available": True}
    return {
        "id": source_id,
        "name": row.name if row else source_id,
        "country": row.country if row else None,
        "language": row.language if row else None,
        "type": row.type if row else None,
        "access_policy": row.access_policy if row else "link_only",
        "profile_available": False,
    }


def create_app(
    engine: Engine,
    registry: list[SourceEntry],
    *,
    client: httpx.Client | None = None,
    now: Callable[[], datetime] | None = None,
    admin_token: str | None = None,
) -> FastAPI:
    app = FastAPI(title="NOW: News of World")
    entries = {e.id: e for e in registry}
    http = client or httpx.Client(timeout=10)
    clock = now or (lambda: datetime.now(UTC))
    weights = {e.id: QUALITY_WEIGHT[e.quality] for e in registry}

    def get_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    def article_json(a: Article, rows: dict[str, Source]) -> dict[str, Any]:
        return {
            "id": a.id,
            "title": a.title,
            "url": a.canonical_url,
            "extract": a.extract,
            "published_at": _iso(a.published_at),
            "agency": a.agency,
            "source": source_profile(a.source_id, rows.get(a.source_id), entries.get(a.source_id)),
        }

    def ranked(
        session: Session, hours: int, limit: int, section: str | None
    ) -> list[dict[str, Any]]:
        at = clock()
        query = select(Story).where(
            Story.last_published_at >= at - timedelta(hours=hours), Story.article_count > 0
        )
        if section and section.lower() != "world":
            in_section = (
                select(Article.story_id)
                .join(Source, Source.id == Article.source_id)
                .where(Source.country == section.upper())
            )
            query = query.where(Story.id.in_(in_section))
        stories = session.scalars(query).all()
        if not stories:
            return []
        ids = [s.id for s in stories]
        by_story: dict[int, list[Article]] = {i: [] for i in ids}
        for a in session.scalars(
            select(Article)
            .where(Article.story_id.in_(ids))
            .order_by(Article.published_at, Article.id)
        ):
            if a.story_id is not None:
                by_story[a.story_id].append(a)
        summaries = {
            r.story_id: r.summary_json
            for r in session.scalars(
                select(StorySummaryRow).where(StorySummaryRow.story_id.in_(ids))
            )
        }
        sources = {s.id: s for s in session.scalars(select(Source))}
        scored: list[tuple[float, dict[str, Any]]] = []
        for story in stories:
            arts = by_story[story.id]
            if not arts:
                continue
            rows = [
                ArticleRow(
                    a.id,
                    a.source_id,
                    a.title,
                    a.extract,
                    a.published_at,
                    a.agency,
                    a.syndication_key,
                )
                for a in arts
            ]
            stats = build_stats(rows, weights)
            score = trend_score(stats, at)
            scored.append(
                (
                    score,
                    card(
                        story,
                        arts,
                        stats.independent_sources,
                        score,
                        sources,
                        summaries.get(story.id),
                    ),
                )
            )
        scored.sort(key=lambda t: (-t[0], -t[1]["id"]))
        return [c for _, c in scored[:limit]]

    def card(
        story: Story,
        arts: list[Article],
        independent: int,
        score: float,
        sources: dict[str, Source],
        summary: dict[str, Any] | None,
    ) -> dict[str, Any]:
        primary = next((a for a in arts if a.id == story.primary_article_id), arts[0])
        return {
            "id": story.id,
            "title": primary.title,
            "primary_article": article_json(primary, sources),
            "independent_sources": independent,
            "article_count": len(arts),
            "first_published_at": _iso(story.first_published_at),
            "last_published_at": _iso(story.last_published_at),
            "score": round(score, 4),
            "summary": summary,
        }

    @app.get("/digest")
    def digest(session: Annotated[Session, Depends(get_session)]) -> dict[str, Any]:
        return {"stories": ranked(session, DIGEST_HOURS, DIGEST_MAX, None), "end": True}

    @app.get("/stories")
    def stories(
        session: Annotated[Session, Depends(get_session)],
        section: Annotated[str | None, Query(max_length=8)] = None,
    ) -> dict[str, Any]:
        return {"stories": ranked(session, STORIES_HOURS, STORIES_MAX, section), "end": True}

    @app.get("/stories/{story_id}")
    def story_detail(
        story_id: int, session: Annotated[Session, Depends(get_session)]
    ) -> dict[str, Any]:
        story = session.get(Story, story_id)
        if story is None:
            raise HTTPException(404, "story not found")
        arts = session.scalars(
            select(Article)
            .where(Article.story_id == story_id)
            .order_by(Article.published_at, Article.id)
        ).all()
        if not arts:
            raise HTTPException(404, "story has no articles")
        sources = {s.id: s for s in session.scalars(select(Source))}
        rows = [
            ArticleRow(
                a.id, a.source_id, a.title, a.extract, a.published_at, a.agency, a.syndication_key
            )
            for a in arts
        ]
        stats = build_stats(rows, weights)
        summary_row = session.get(StorySummaryRow, story_id)
        base = card(
            story,
            list(arts),
            stats.independent_sources,
            trend_score(stats, clock()),
            sources,
            summary_row.summary_json if summary_row else None,
        )
        return {**base, "articles": [article_json(a, sources) for a in arts]}

    @app.get("/sources")
    def list_sources(session: Annotated[Session, Depends(get_session)]) -> dict[str, Any]:
        rows = {s.id: s for s in session.scalars(select(Source).order_by(Source.id))}
        out = [source_profile(e.id, rows.get(e.id), e) | {"feed_url": e.feed_url} for e in registry]
        out += [
            source_profile(r.id, r, None) | {"feed_url": r.feed_url}
            for r in rows.values()
            if r.id not in entries
        ]
        return {"sources": out}

    @app.post("/sources/opml")
    async def import_opml(request: Request) -> dict[str, int]:
        if not admin_token:
            raise HTTPException(403, "OPML import is disabled: no admin token configured")
        supplied = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(supplied.encode(), admin_token.encode()):
            raise HTTPException(401, "admin token required", headers={"WWW-Authenticate": "Bearer"})
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > OPML_MAX_BYTES:
                raise HTTPException(413, "OPML too large")
        try:
            feeds = parse_opml(body)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if len(feeds) > OPML_MAX_FEEDS:
            raise HTTPException(413, f"too many feeds (max {OPML_MAX_FEEDS} per request)")
        return await run_in_threadpool(_store_feeds, feeds)

    def _store_feeds(feeds: list[Any]) -> dict[str, int]:
        created = skipped = 0
        with Session(engine) as session:
            known = {e.feed_url for e in registry} | set(session.scalars(select(Source.feed_url)))
            for feed in feeds:
                if feed.feed_url in known:
                    skipped += 1
                    continue
                known.add(feed.feed_url)
                slug = re.sub(r"[^a-z0-9]+", "-", feed.title.lower()).strip("-")[:40] or "feed"
                digest_ = hashlib.sha1(feed.feed_url.encode(), usedforsecurity=False).hexdigest()[
                    :6
                ]
                session.add(
                    Source(
                        id=f"opml-{slug}-{digest_}",
                        name=feed.title,
                        feed_url=feed.feed_url,
                        access_policy="link_only",
                    )
                )
                created += 1
            session.commit()
        return {"created": created, "skipped": skipped}

    @app.get("/read")
    def read(
        response: Response,
        url: Annotated[str, Query(max_length=2048)],
        session: Annotated[Session, Depends(get_session)],
    ) -> dict[str, Any]:
        """Reader mode: only for URLs of stored articles (no open proxy); text is never stored."""
        try:
            canonical = canonicalize_url(url)
        except ValueError as exc:
            raise HTTPException(400, "invalid url") from exc
        article = session.scalar(select(Article).where(Article.canonical_url == canonical))
        if article is None:
            raise HTTPException(404, "unknown article")
        entry = entries.get(article.source_id)
        refusal = {"original_url": article.canonical_url}
        if entry is None:
            raise HTTPException(403, {"reason": "source has no access policy", **refusal})
        try:
            result = fetch_reader(article.canonical_url, entry, http)
        except ReaderRefused as exc:
            raise HTTPException(403, {"reason": str(exc), **refusal}) from exc
        except ReaderFailed as exc:
            raise HTTPException(502, {"reason": str(exc), **refusal}) from exc
        response.headers["Cache-Control"] = "no-store"
        return {
            "url": result.url,
            "title": result.title,
            "text": result.text,
            "article_id": article.id,
        }

    return app


def create_app_from_env() -> FastAPI:
    settings = Settings.from_env(os.environ)
    return create_app(
        get_engine(settings.database_url),
        load_registry(settings.sources_path),
        admin_token=settings.admin_token,
    )
