"""Public read API (FastAPI). Reads the DB; never calls an LLM and never stores article text."""

import hmac
import ipaddress
import math
import os
import threading
from collections import OrderedDict, deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import DateTime, Engine, Float, case, cast, extract, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, defer

from now.config import Settings, quiet_http_loggers
from now.db import get_engine
from now.models import Article, Source, Story
from now.models import StorySummary as StorySummaryRow
from now.opml import normalize_feed_url, parse_opml, source_id_for
from now.reader import ReaderFailed, ReaderRefused, RobotsCache, fetch_reader
from now.registry import SourceEntry, load_registry
from now.trend import (
    DEFAULT_QUALITY,
    HALF_LIFE_HOURS,
    VELOCITY_CAP,
    ArticleRow,
    build_stats,
    trend_score,
)
from now.urls import canonicalize_url

# Task 13: "world" is everything, "chile" the stories mostly reported by Chilean outlets, the rest
# are the topics of now.topics (screen = film and television)
Section = Literal["world", "chile", "business", "tech", "health", "screen", "sport"]
# Task 15: "trend" = by independent coverage (the original order), "recent" = newest report first
Sort = Literal["trend", "recent"]
# Task 16: the language a summary is read in; English always exists, Spanish when the worker wrote it
SummaryLang = Literal["en", "es"]
CHILE_COUNTRY = "CL"
DIGEST_HOURS = 24
DIGEST_MAX = 20
STORIES_HOURS = 24 * 7
STORIES_MAX = 50
OPML_MAX_BYTES = 1_000_000
OPML_MAX_FEEDS = 200
AUTH_MAX_FAILURES = 10
AUTH_WINDOW_S = 300.0
READ_MAX_PER_MIN = 30
READ_MAX_CONCURRENT = 4  # a read can take ~60 s: never let them fill the shared thread pool
SOURCES_PAGE_MAX = 500
QUALITY_WEIGHT = {"high": 1.0, "medium": 0.7, "low": 0.4}
CARD_OUTLETS = 3  # outlet names a list row shows before "and N more"
# the in-process cache of story pages and source pages (Task 36): how many of each are kept
DETAIL_CACHE_MAX = 200
CARD_COVERAGE_DOTS = 24  # at most this many marks in the mini coverage bar of a row
NO_COUNTRY = {"INT"}  # international, not a country to count


class _Window:
    """In-memory sliding window per key (per process). Memory is bounded: a key whose hits
    have all expired is dropped, and at most MAX_KEYS keys are kept (the least recently used
    is evicted), so an attacker rotating source addresses cannot grow the process. Endpoints
    that are plain `def` run in a thread pool, so every method takes the lock."""

    MAX_KEYS = 10_000

    def __init__(self, limit: int, seconds: float) -> None:
        self.limit, self.seconds = limit, seconds
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def _live(self, key: str, now: float) -> deque[float] | None:
        hits = self._hits.get(key)
        if hits is None:
            return None
        while hits and hits[0] <= now - self.seconds:
            hits.popleft()
        if not hits:
            del self._hits[key]
            return None
        return hits

    def blocked(self, key: str, now: float) -> bool:
        with self._lock:
            hits = self._live(key, now)
            return hits is not None and len(hits) >= self.limit

    def consume(self, key: str, now: float) -> bool:
        """Atomically: False when the key is over its limit, otherwise record a hit."""
        with self._lock:
            hits = self._live(key, now)
            if hits is not None and len(hits) >= self.limit:
                return False
            self._add_locked(key, hits, now)
            return True

    def _add_locked(self, key: str, hits: deque[float] | None, now: float) -> None:
        if hits is None:
            hits = self._hits[key] = deque()
            while len(self._hits) > self.MAX_KEYS:
                self._hits.popitem(last=False)
        else:
            self._hits.move_to_end(key)
        hits.append(now)

    def add(self, key: str, now: float) -> None:
        with self._lock:
            self._add_locked(key, self._live(key, now), now)


def _rate_key(address: str) -> str:
    """One bucket per IPv4 address and per IPv6 /64 (a host controls its whole /64, so
    rotating inside it must not give a fresh quota). Unparseable values share one bucket."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return "invalid"
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def _client_key(request: Request, trusted_proxy_hops: int = 0) -> str:
    """The peer address; behind `trusted_proxy_hops` reverse proxies, the address that the
    outermost trusted proxy appended to X-Forwarded-For (the header is otherwise ignored,
    since any client can forge it)."""
    host = request.client.host if request.client else "unknown"
    if trusted_proxy_hops > 0:
        parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",")]
        parts = [p for p in parts if p]
        if len(parts) >= trusted_proxy_hops:
            host = parts[-trusted_proxy_hops]
    return _rate_key(host)


_EPOCH = datetime.min.replace(tzinfo=UTC)


@dataclass
class _Scored:
    """A story of a list with its exact score, before its card is built."""

    score: float
    story: Story
    arts: list[Article]
    independent: int
    wire_outlets: int
    sources: dict[str, Source]


class _TtlCache:
    """The last `max_items` answers, each for `ttl_s` seconds (0 = keep nothing). Errors raised by
    `build` are not kept."""

    def __init__(self, ttl_s: float, max_items: int, clock: Callable[[], datetime]) -> None:
        self.ttl_s, self.max_items, self.clock = ttl_s, max_items, clock
        self._items: OrderedDict[tuple[Any, ...], tuple[datetime, dict[str, Any]]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple[Any, ...], build: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        if self.ttl_s <= 0:
            return build()
        at = self.clock()
        with self._lock:
            hit = self._items.get(key)
            if hit is not None and (at - hit[0]).total_seconds() < self.ttl_s:
                self._items.move_to_end(key)
                return hit[1]
        value = build()
        with self._lock:
            self._items[key] = (at, value)
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)
        return value

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def public_summary(raw: dict[str, Any] | None, lang: SummaryLang = "en") -> dict[str, Any] | None:
    """The summary in the language asked for, and the language it really is in. Spanish is stored
    next to the English claims (Task 16); a story without it, or whose Spanish was not kept, gets
    the English one: never an empty summary, never a translation made at read time."""
    if raw is None:
        return None
    if lang != "en":
        translated = (raw.get("translations") or {}).get(lang)
        if isinstance(translated, dict) and translated.get("claims"):
            return {"claims": translated["claims"], "lang": lang}
    return {"claims": raw["claims"], "lang": "en"}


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
    trusted_proxy_hops: int = 0,
    read_concurrency: int = READ_MAX_CONCURRENT,
    cache_ttl_s: float = 0.0,
    exhaustive_ranking: bool = False,
    ranking_batch: int | None = None,
) -> FastAPI:
    app = FastAPI(title="NOW: News of World")
    entries = {e.id: e for e in registry}
    http = client or httpx.Client(timeout=10)
    clock = now or (lambda: datetime.now(UTC))
    weights = {e.id: QUALITY_WEIGHT[e.quality] for e in registry}
    robots = RobotsCache()
    auth_failures = _Window(AUTH_MAX_FAILURES, AUTH_WINDOW_S)
    read_hits = _Window(READ_MAX_PER_MIN, 60.0)
    read_slots = threading.BoundedSemaphore(read_concurrency)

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

    def scored_stories(session: Session, stories: list[Story], at: datetime) -> list[_Scored]:
        """The exact score of each story (those without articles are left out). The summaries are
        not read here: only the stories that end up in the list need them (Task 31 review)."""
        if not stories:
            return []
        ids = [s.id for s in stories]
        by_story: dict[int, list[Article]] = {i: [] for i in ids}
        for a in session.scalars(
            select(Article)
            .options(defer(Article.embedding))
            .where(Article.story_id.in_(ids))
            .order_by(Article.published_at, Article.id)
        ):
            if a.story_id is not None:
                by_story[a.story_id].append(a)
        needed = {a.source_id for arts in by_story.values() for a in arts}
        sources = {s.id: s for s in session.scalars(select(Source).where(Source.id.in_(needed)))}
        scored: list[_Scored] = []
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
                    outlet_key(a.source_id, sources),
                )
                for a in arts
            ]
            stats = build_stats(rows, weights)
            scored.append(
                _Scored(
                    trend_score(stats, at),
                    story,
                    arts,
                    stats.independent_sources,
                    stats.wire_outlets,
                    sources,
                )
            )
        return scored

    def top(scored: list[_Scored], limit: int, sort: Sort) -> list[_Scored]:
        if sort == "recent":
            # newest report first; the id breaks ties so the order is stable between requests. The
            # instants are compared as instants, not as text: with a session time zone that has
            # daylight saving, the offsets of two strings differ
            scored.sort(
                key=lambda t: (t.story.last_published_at or _EPOCH, t.story.id), reverse=True
            )
        else:
            scored.sort(key=lambda t: (-t.score, -t.story.id))
        return scored[:limit]

    def cards(session: Session, picked: list[_Scored]) -> list[dict[str, Any]]:
        summaries = {
            r.story_id: r.summary_json
            for r in session.scalars(
                select(StorySummaryRow).where(
                    StorySummaryRow.story_id.in_([p.story.id for p in picked])
                )
            )
        }
        return [
            card(
                p.story,
                p.arts,
                p.independent,
                p.wire_outlets,
                p.score,
                p.sources,
                summaries.get(p.story.id),
            )
            for p in picked
        ]

    def ranked(
        session: Session, hours: int, limit: int, section: Section, sort: Sort = "trend"
    ) -> list[dict[str, Any]]:
        at = clock()
        in_window = (
            Story.last_published_at >= at - timedelta(hours=hours),
            Story.article_count > 0,
        )
        # the centroid (a 384-float vector) is only for the worker: never hydrate it here
        query = select(Story).options(defer(Story.centroid)).where(*in_window)
        if section == "chile":
            # Chilean news = the story reads as Chilean (the worker's contest, Story.chile) AND at
            # least half of its articles come from Chilean outlets. Neither alone is enough: a
            # Chilean outlet covering a foreign story reads as foreign, and a foreign wire story
            # that one Chilean outlet republished is under half. Only the window is scanned.
            chilean = (
                select(Article.story_id)
                .join(Source, Source.id == Article.source_id)
                .where(Article.story_id.in_(select(Story.id).where(*in_window)))
                .group_by(Article.story_id)
                .having(
                    func.sum(case((Source.country == CHILE_COUNTRY, 1), else_=0)) * 2
                    >= func.count()
                )
            )
            query = query.where(Story.chile.is_(True), Story.id.in_(chilean))
        elif section == "world":
            # everything except sport, which lives in its own section (a story without a topic stays)
            query = query.where(or_(Story.topic.is_(None), Story.topic != "sport"))
        else:
            query = query.where(Story.topic == section)
        # The score of a story needs all its articles and a week holds tens of thousands of stories:
        # reading all of them for a list of 50 was about 18 MB per request (Task 31). The stories
        # are visited from the best score they could have downwards, and the visit stops when no
        # unseen story can beat the best `limit` already scored. `exhaustive_ranking` reads them
        # all, the old way: the tests compare both.
        if not exhaustive_ranking and not session.in_transaction():
            # the visit is several statements: one snapshot, so the worker's commits in between
            # cannot change a bound or an article after it was read
            session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        if exhaustive_ranking:
            return cards(
                session,
                top(scored_stories(session, list(session.scalars(query).all()), at), limit, sort),
            )
        if sort == "recent":
            # the newest report first does not depend on the score: the database orders and cuts
            newest = (
                query.where(
                    Story.id.in_(select(Article.story_id).where(Article.story_id.is_not(None)))
                )
                .order_by(Story.last_published_at.desc(), Story.id.desc())
                .limit(limit)
            )
            return cards(
                session,
                top(scored_stories(session, list(session.scalars(newest).all()), at), limit, sort),
            )
        counts = (
            select(
                Article.story_id.label("sid"),
                func.count().label("n"),
                func.min(Article.published_at).label("first"),
                func.max(Article.published_at).label("last"),
            )
            .where(Article.story_id.in_(select(Story.id).where(*in_window)))
            .group_by(Article.story_id)
            .subquery()
        )
        span_h = func.greatest(
            cast(extract("epoch", counts.c.last - counts.c.first), Float) / 3600, 1.0
        )
        velocity = func.least(counts.c.n / span_h, VELOCITY_CAP) / VELOCITY_CAP
        age_h = func.greatest(
            cast(extract("epoch", literal(at, DateTime(timezone=True)) - counts.c.last), Float)
            / 3600,
            0.0,
        )
        # an upper bound of trend_score: the independent sources are at most the articles, the
        # quality at most the best weight; the velocity and the age are the score's own
        best = max([DEFAULT_QUALITY, *weights.values()])
        bound = (
            (func.ln(1 + counts.c.n) / math.log(2))
            * (1 + velocity)
            * best
            * func.power(0.5, age_h / HALF_LIFE_HOURS)
            * (1 + 1e-9)
        )
        ordered = (
            query.join(counts, counts.c.sid == Story.id)
            .add_columns(bound.label("bound"))
            .order_by(bound.desc(), Story.id.desc())
        )
        batch = ranking_batch or max(limit * 2, 40)
        got: dict[int, _Scored] = {}
        offset = 0
        while True:
            page = session.execute(ordered.offset(offset).limit(batch + 1)).all()
            for sc in scored_stories(session, [r[0] for r in page[:batch]], at):
                got[sc.story.id] = sc
            offset += batch
            if len(page) <= batch:
                break
            if len(got) >= limit:
                kth = sorted((v.score for v in got.values()), reverse=True)[limit - 1]
                if kth > float(page[batch][1]):
                    break
        return cards(session, top(list(got.values()), limit, sort))

    lists: dict[tuple[int, int, str, str], tuple[datetime, list[dict[str, Any]]]] = {}
    build_locks: dict[tuple[int, int, str, str], threading.Lock] = {}
    build_locks_guard = threading.Lock()

    def ranked_cached(
        session: Session, hours: int, limit: int, section: Section, sort: Sort
    ) -> list[dict[str, Any]]:
        """`ranked` reads every story of the window with all its articles and summaries; the worker
        changes them once an hour, so a list is kept for `cache_ttl_s` seconds (Task 30). The
        cache lives in this process: a restart or another machine starts empty."""
        if cache_ttl_s <= 0:
            return ranked(session, hours, limit, section, sort)
        key = (hours, limit, section, sort)

        def fresh() -> list[dict[str, Any]] | None:
            hit = lists.get(key)
            if hit is not None and (clock() - hit[0]).total_seconds() < cache_ttl_s:
                return hit[1]
            return None

        if (found := fresh()) is not None:
            return found
        with build_locks_guard:
            lock = build_locks.setdefault(key, threading.Lock())
        with lock:  # one request rebuilds a list that expired; the others wait and use its result
            if (found := fresh()) is not None:
                return found
            at = clock()
            result = ranked(session, hours, limit, section, sort)
            lists[key] = (at, result)
            return result

    story_pages = _TtlCache(cache_ttl_s, DETAIL_CACHE_MAX, clock)
    source_pages = _TtlCache(cache_ttl_s, DETAIL_CACHE_MAX, clock)

    def outlet_key(source_id: str, sources: dict[str, Source]) -> str:
        """The outlet a feed belongs to: the id of its main feed when it is a section of one
        (Task 27), else itself. The registry is the truth, the database row covers a feed that is
        no longer in it."""
        entry, row = entries.get(source_id), sources.get(source_id)
        if entry is not None:
            return entry.outlet or entry.id
        return (row.outlet if row is not None and row.outlet else None) or source_id

    def outlets_and_countries(
        arts: list[Article], sources: dict[str, Source]
    ) -> tuple[list[dict[str, str]], list[str]]:
        """The distinct outlets in order of their first article, and the distinct countries of
        those outlets, the one with most articles first. A country is where the outlet is from,
        not where the event happened."""
        outlets: dict[str, str] = {}
        per_country: dict[str, int] = {}
        for a in arts:
            entry, row = entries.get(a.source_id), sources.get(a.source_id)
            key = outlet_key(a.source_id, sources)
            if key not in outlets:
                main, main_row = entries.get(key), sources.get(key)
                outlets[key] = (
                    (main.name if main else None)
                    or (main_row.name if main_row else None)
                    or (entry.name if entry else None)
                    or (row.name if row else a.source_id)
                )
            country = entry.country if entry else (row.country if row else None)
            if country and country not in NO_COUNTRY:
                per_country[country] = per_country.get(country, 0) + 1
        ordered = sorted(per_country, key=lambda c: (-per_country[c], c))
        return [{"id": i, "name": n} for i, n in outlets.items()], ordered

    def coverage_marks(
        arts: list[Article], sources: dict[str, Source]
    ) -> list[dict[str, Any]] | None:
        """The articles as marks on the story's own time axis (0 = first report, 100 = last), the
        mini version of the timeline on the story page. None when there is nothing to draw: fewer
        than two outlets with a dated article, or all at the same instant (DESIGN.md 5.12)."""
        dated = sorted(
            ((a.published_at, a.id, a) for a in arts if a.published_at is not None),
            key=lambda t: (t[0], t[1]),
        )
        if len({outlet_key(a.source_id, sources) for _, _, a in dated}) < 2:
            return None
        start, end = dated[0][0], dated[-1][0]
        if end == start:
            return None
        span = (end - start).total_seconds()
        marks = [
            {"at": round((at - start).total_seconds() / span * 100, 1), "wire": bool(a.agency)}
            for at, _, a in dated
        ]
        if len(marks) > CARD_COVERAGE_DOTS:
            last = len(marks) - 1
            marks = [
                marks[round(i * last / (CARD_COVERAGE_DOTS - 1))] for i in range(CARD_COVERAGE_DOTS)
            ]
        return marks

    def card(
        story: Story,
        arts: list[Article],
        independent: int,
        wire_outlets: int,
        score: float,
        sources: dict[str, Source],
        summary: dict[str, Any] | None,
        lang: SummaryLang = "en",
    ) -> dict[str, Any]:
        primary = next((a for a in arts if a.id == story.primary_article_id), arts[0])
        outlets, countries = outlets_and_countries(arts, sources)
        return {
            "id": story.id,
            "topic": story.topic,
            "outlets": outlets[:CARD_OUTLETS],
            "outlet_count": len(outlets),
            "countries": countries,
            "coverage": coverage_marks(arts, sources),
            "title": primary.title,
            "primary_article": article_json(primary, sources),
            "independent_sources": independent,
            "wire_outlet_count": wire_outlets,
            "article_count": len(arts),
            "first_published_at": _iso(story.first_published_at),
            "last_published_at": _iso(story.last_published_at),
            "score": round(score, 4),
            "summary": public_summary(summary, lang),
        }

    @app.get("/digest")
    def digest(
        session: Annotated[Session, Depends(get_session)],
        section: Section = "world",
        sort: Sort = "trend",
    ) -> dict[str, Any]:
        return {
            "stories": ranked_cached(session, DIGEST_HOURS, DIGEST_MAX, section, sort),
            "end": True,
        }

    @app.get("/stories")
    def stories(
        session: Annotated[Session, Depends(get_session)],
        section: Section = "world",
        sort: Sort = "trend",
    ) -> dict[str, Any]:
        return {
            "stories": ranked_cached(session, STORIES_HOURS, STORIES_MAX, section, sort),
            "end": True,
        }

    @app.get("/stories/{story_id}")
    def story_detail(
        story_id: Annotated[int, Path(ge=1, le=2**31 - 1)],
        session: Annotated[Session, Depends(get_session)],
        lang: SummaryLang = "en",
    ) -> dict[str, Any]:
        return story_pages.get((story_id, lang), lambda: story_page(session, story_id, lang))

    def story_page(session: Session, story_id: int, lang: SummaryLang) -> dict[str, Any]:
        story = session.get(Story, story_id, options=[defer(Story.centroid)])
        if story is None:
            raise HTTPException(404, "story not found")
        arts = session.scalars(
            select(Article)
            .options(defer(Article.embedding))
            .where(Article.story_id == story_id)
            .order_by(Article.published_at, Article.id)
        ).all()
        if not arts:
            raise HTTPException(404, "story has no articles")
        needed = {a.source_id for a in arts}
        sources = {s.id: s for s in session.scalars(select(Source).where(Source.id.in_(needed)))}
        rows = [
            ArticleRow(
                a.id,
                a.source_id,
                a.title,
                a.extract,
                a.published_at,
                a.agency,
                a.syndication_key,
                outlet_key(a.source_id, sources),
            )
            for a in arts
        ]
        stats = build_stats(rows, weights)
        summary_row = session.get(StorySummaryRow, story_id)
        base = card(
            story,
            list(arts),
            stats.independent_sources,
            stats.wire_outlets,
            trend_score(stats, clock()),
            sources,
            summary_row.summary_json if summary_row else None,
            lang,
        )
        return {**base, "articles": [article_json(a, sources) for a in arts]}

    @app.get("/sources")
    def list_sources(
        session: Annotated[Session, Depends(get_session)],
        limit: Annotated[int, Query(ge=1, le=SOURCES_PAGE_MAX)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict[str, Any]:
        """Curated sources first (with their feed_url), then imported ones. Imported feeds show
        only their host: their URL can carry a private token."""
        return source_pages.get((limit, offset), lambda: source_page(session, limit, offset))

    def source_page(session: Session, limit: int, offset: int) -> dict[str, Any]:
        extra = select(Source).where(Source.id.not_in(list(entries))).order_by(Source.id)
        total = len(registry) + int(
            session.scalar(
                select(func.count()).select_from(Source).where(Source.id.not_in(list(entries)))
            )
            or 0
        )
        page: list[dict[str, Any]] = []
        curated = registry[offset : offset + limit]
        rows = {
            s.id: s for s in session.scalars(select(Source).where(Source.id.in_(list(entries))))
        }
        page += [
            source_profile(e.id, rows.get(e.id), e) | {"feed_url": e.feed_url} for e in curated
        ]
        room = limit - len(page)
        if room > 0:
            skip = max(offset - len(registry), 0)
            for r in session.scalars(extra.offset(skip).limit(room)):
                page.append(source_profile(r.id, r, None) | {"host": urlsplit(r.feed_url).hostname})
        return {"sources": page, "total": total, "limit": limit, "offset": offset}

    @app.post("/sources/opml")
    async def import_opml(request: Request) -> dict[str, int]:
        if not admin_token:
            raise HTTPException(403, "OPML import is disabled: no admin token configured")
        key, at = _client_key(request, trusted_proxy_hops), clock().timestamp()
        if auth_failures.blocked(key, at):
            raise HTTPException(
                429, "too many failed attempts", headers={"Retry-After": str(int(AUTH_WINDOW_S))}
            )
        scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(
            supplied.strip().encode(), admin_token.encode()
        ):
            auth_failures.add(key, at)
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
        """Idempotent: ids derive from the normalized URL and a clash never raises."""
        created = skipped = 0
        with Session(engine) as session:
            known = {normalize_feed_url(e.feed_url) for e in registry}
            known |= {normalize_feed_url(u) for u in session.scalars(select(Source.feed_url))}
            for feed in feeds:
                normalized = normalize_feed_url(feed.feed_url)
                if normalized in known:
                    skipped += 1
                    continue
                known.add(normalized)
                stmt = (
                    insert(Source)
                    .values(
                        id=source_id_for(feed),
                        name=feed.title[:200],
                        feed_url=feed.feed_url,
                        access_policy="link_only",
                    )
                    .on_conflict_do_nothing(index_elements=["id"])
                    .returning(Source.id)
                )
                if session.execute(stmt).scalar_one_or_none() is None:
                    skipped += 1
                else:
                    created += 1
            session.commit()
        source_pages.clear()
        return {"created": created, "skipped": skipped}

    @app.get("/read")
    def read(
        request: Request, response: Response, url: Annotated[str, Query(max_length=2048)]
    ) -> dict[str, Any]:
        """Reader mode: only for URLs of stored articles (no open proxy); text is never stored.
        The DB connection is released before the (slow) download starts."""
        key, at = _client_key(request, trusted_proxy_hops), clock().timestamp()
        if not read_hits.consume(key, at):
            raise HTTPException(429, "too many reads", headers={"Retry-After": "60"})
        try:
            canonical = canonicalize_url(url)
        except ValueError as exc:
            raise HTTPException(400, "invalid url") from exc
        with Session(engine) as session:
            article = session.scalar(
                select(Article)
                .options(defer(Article.embedding))
                .where(Article.canonical_url == canonical)
            )
            if article is None:
                raise HTTPException(404, "unknown article")
            article_id, source_id, article_url = (
                article.id,
                article.source_id,
                article.canonical_url,
            )
        entry = entries.get(source_id)
        refusal = {"original_url": article_url}
        if entry is None:
            raise HTTPException(403, {"reason": "source has no access policy", **refusal})
        if not read_slots.acquire(blocking=False):
            raise HTTPException(503, "reader is busy", headers={"Retry-After": "5"})
        try:
            result = fetch_reader(article_url, entry, http, robots)
        except ReaderRefused as exc:
            raise HTTPException(403, {"reason": str(exc), **refusal}) from exc
        except ReaderFailed as exc:
            raise HTTPException(502, {"reason": str(exc), **refusal}) from exc
        finally:
            read_slots.release()
        response.headers["Cache-Control"] = "no-store"
        return {
            "url": result.url,
            "title": result.title,
            "text": result.text,
            "article_id": article_id,
        }

    return app


def create_app_from_env() -> FastAPI:
    quiet_http_loggers()
    settings = Settings.from_env(os.environ)
    return create_app(
        get_engine(settings.database_url),
        load_registry(settings.sources_path),
        admin_token=settings.admin_token,
        trusted_proxy_hops=settings.trusted_proxy_hops,
        cache_ttl_s=settings.api_cache_s,
    )
