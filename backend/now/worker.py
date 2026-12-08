"""Worker: one ingestion cycle (fetch, normalize, embed, cluster, enrich). The only LLM caller."""

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from now.cluster import assign_pending, embed_pending
from now.config import Settings
from now.db import get_engine
from now.enrich import enrich_story
from now.ingest import USER_AGENT, DomainLimiter, ingest_sources
from now.llm import LLMProvider, provider_from_env
from now.models import Article, Source, Story
from now.normalize import normalize_pending
from now.registry import SourceEntry, load_registry

log = logging.getLogger("now.worker")

CYCLE_LOCK_KEY = 7_204_001  # pg advisory lock: one cycle at a time (clustering is not re-entrant)
ENRICH_WINDOW_HOURS = 72


@dataclass
class CycleReport:
    fetched: int = 0
    new_articles: int = 0
    new_stories: int = 0
    enriched: int = 0
    errors: list[str] = field(default_factory=list)


def _db_only_sources(session: Session, known: set[str]) -> list[SourceEntry]:
    """Sources imported by OPML have no curated profile. They are fetched as link_only and
    their unknown fields stay None: nothing is invented for them (model_construct skips
    the validation that demands a profile)."""
    rows = session.scalars(select(Source).where(Source.id.not_in(known))).all()
    return [
        SourceEntry.model_construct(
            id=r.id,
            name=r.name,
            feed_url=r.feed_url,
            access_policy="link_only",
            country=r.country,
            language=r.language,
            type=r.type,
        )
        for r in rows
    ]


def _max_id(session: Session, column: object) -> int:
    return int(session.scalar(select(func.coalesce(func.max(column), 0))) or 0)


def _cycle(
    session: Session,
    settings: Settings,
    client: httpx.Client,
    provider: LLMProvider,
    report: CycleReport,
) -> None:
    registry = load_registry(settings.sources_path)
    sources = registry + _db_only_sources(session, {e.id for e in registry})
    article_mark, story_mark = _max_id(session, Article.id), _max_id(session, Story.id)

    results = ingest_sources(
        session, sources, client, limiter=DomainLimiter(settings.domain_interval_s)
    )
    report.fetched = sum(1 for r in results.values() if r.status == "ok")
    report.errors += [f"feed {sid}: {r.error}" for sid, r in results.items() if r.status == "error"]

    normalize_pending(session, {s.id: s for s in sources})
    embed_pending(session)
    assign_pending(session)
    report.new_articles = int(
        session.scalar(select(func.count()).select_from(Article).where(Article.id > article_mark))
        or 0
    )
    report.new_stories = int(
        session.scalar(select(func.count()).select_from(Story).where(Story.id > story_mark)) or 0
    )

    cutoff = datetime.now(UTC) - timedelta(hours=ENRICH_WINDOW_HOURS)
    story_ids = session.scalars(
        select(Story.id)
        .where(Story.last_published_at >= cutoff)
        .order_by(Story.last_published_at.desc())
        .limit(settings.enrich_limit)
    ).all()
    for story_id in story_ids:
        try:
            report.enriched += int(enrich_story(session, provider, story_id))
        except (httpx.HTTPError, ValueError) as exc:
            session.rollback()
            # type only: never echo exception text, it may carry URLs or provider details
            report.errors.append(f"enrich story {story_id}: {type(exc).__name__}")


def run_cycle(settings: Settings, client: httpx.Client, provider: LLMProvider) -> CycleReport:
    report = CycleReport()
    engine = get_engine(settings.database_url)
    try:
        with engine.connect() as lock_conn:
            got = lock_conn.execute(
                text("SELECT pg_try_advisory_lock(:k)"), {"k": CYCLE_LOCK_KEY}
            ).scalar()
            lock_conn.commit()
            if not got:
                report.errors.append("another cycle is running")
                return report
            try:
                with Session(engine) as session:
                    _cycle(session, settings, client, provider, report)
            finally:
                lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CYCLE_LOCK_KEY})
                lock_conn.commit()
    finally:
        engine.dispose()
    return report


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    try:
        provider = provider_from_env(os.environ)
    except KeyError as exc:
        print(f"missing environment variable {exc.args[0]}", file=sys.stderr)
        return 2
    settings = Settings.from_env(os.environ)
    with httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}) as client:
        report = run_cycle(settings, client, provider)
    print(json.dumps(asdict(report)))
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
