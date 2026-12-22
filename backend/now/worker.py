"""Worker: one ingestion cycle (fetch, normalize, embed, cluster, topic, enrich). The only LLM caller."""

import json
import logging
import os
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
from sqlalchemy import Connection, func, select, text
from sqlalchemy.orm import Session

from now.cluster import assign_pending, embed_pending
from now.config import Settings, quiet_http_loggers
from now.db import CYCLE_LOCK_KEY, get_engine, url_from_env
from now.enrich import enrich_story
from now.ingest import INGEST_BUDGET_S, USER_AGENT, DomainLimiter, ingest_sources
from now.llm import LLMProvider, provider_from_env
from now.models import Article, Source, Story
from now.models import StorySummary as StorySummaryRow
from now.normalize import normalize_pending
from now.publish import D1, due, publish
from now.registry import SourceEntry, load_registry
from now.retention import prune
from now.topics import classify_recent

log = logging.getLogger("now.worker")

ENRICH_WINDOW_HOURS = 72
# The run is red when MORE than this share of the stories it tried to summarise failed: a few
# provider hiccups (a 429, an output that fails validation) are routine, a dead key or a wrong
# model name fails all of them.
ENRICH_FAIL_RATIO = 0.5
ENRICH_ERROR_PREFIX = "enrich story "
# Time kept for the topics and the summaries: the clustering, which grows with the backlog (one
# round trip to the database per article), stops this long before the cycle deadline.
CLUSTER_RESERVE_S = 4 * 60.0
# the publish stage stops writing this long before the cycle deadline (the report still has to print)
PUBLISH_RESERVE_S = 60.0


@dataclass
class CycleReport:
    fetched: int = 0
    new_articles: int = 0
    new_stories: int = 0
    enriched: int = 0
    enrich_attempted: int = 0
    errors: list[str] = field(default_factory=list)
    # seconds each stage took, in the order they ran
    timings: dict[str, float] = field(default_factory=dict)
    # work left for the next cycle because the deadline came first: not an error (nothing is lost,
    # it stays pending) but the report says it, so a cycle that never finishes does not pass unseen
    skipped: list[str] = field(default_factory=list)
    # what the retention rules deleted ("delete" mode) or would delete ("report" mode)
    retention: dict[str, int] = field(default_factory=dict)
    # what the publish stage wrote to D1 (empty when it is off or the last snapshot is recent)
    published: dict[str, int] = field(default_factory=dict)
    # things a green cycle should still say (an optimisation that fell back to the slow way)
    notes: list[str] = field(default_factory=list)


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
            outlet=r.outlet,  # else a removed section would count as one more outlet (Task 36)
        )
        for r in rows
    ]


def _retention_held(session: Session, report: CycleReport, at: datetime) -> str | None:
    """Why nothing should be deleted now. With nothing coming in, deleting only empties the
    database; a clock far from the news would expire all of it."""
    if "all feeds failed" in report.errors:
        return "every feed failed"
    newest = session.scalar(select(func.max(Article.published_at)))
    if newest is None or abs(at - newest) > timedelta(days=1):
        return "no article from the last day"
    return None


def _max_id(session: Session, column: object) -> int:
    return int(session.scalar(select(func.coalesce(func.max(column), 0))) or 0)


class LockLost(Exception):
    """The advisory lock vanished mid-cycle (its connection died): another worker may be running."""


def _lock_held(conn: Connection) -> bool:
    try:
        held = conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE locktype = 'advisory' AND classid = 0 "
                "AND objid = :k AND pid = pg_backend_pid() AND granted)"
            ),
            {"k": CYCLE_LOCK_KEY},
        ).scalar()
        conn.commit()
        return bool(held)
    except Exception:  # noqa: BLE001 - a dead connection means the lock is gone
        return False


def _cycle(
    session: Session,
    settings: Settings,
    client: httpx.Client,
    provider: LLMProvider,
    report: CycleReport,
    lock_ok: Callable[[], bool],
    clock: Callable[[], float] = time.monotonic,
) -> None:
    started = clock()

    def late(reserve: float = 0.0) -> bool:
        return clock() - started > settings.cycle_deadline_s - reserve

    registry = load_registry(settings.sources_path)
    sources = registry + _db_only_sources(session, {e.id for e in registry})
    trusted = {e.id for e in registry}
    marks = {"article": _max_id(session, Article.id), "story": _max_id(session, Story.id)}

    def stage(name: str, fn: Callable[[], None], *, skip_when_late: bool = False) -> None:
        """Each stage runs only while the lock is held; a failure is recorded (type only) and
        the next stage still runs on whatever the previous ones managed to store. A stage that
        only adds on top (topics, summaries) is skipped once the cycle deadline has passed."""
        if not lock_ok():
            raise LockLost
        if skip_when_late and late():
            report.skipped.append(f"{name}: deadline passed, not started")
            log.warning("stage %s: skipped, the cycle deadline has passed", name)
            return
        log.info("stage %s: start (%.0f s into the cycle)", name, clock() - started)
        began = clock()
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - containment boundary between stages
            session.rollback()
            report.errors.append(f"stage {name}: {type(exc).__name__}")
        finally:
            report.timings[name] = round(clock() - began, 1)
            log.info("stage %s: %.1f s", name, report.timings[name])

    def ingest() -> None:
        limiter = DomainLimiter(settings.domain_interval_s)
        results = ingest_sources(
            session,
            sources,
            client,
            limiter=limiter,
            budget_s=min(INGEST_BUDGET_S, settings.cycle_deadline_s),
            workers=settings.fetch_workers,
        )
        report.fetched = sum(1 for r in results.values() if r.status == "ok")
        if results and all(r.status == "error" for r in results.values()):
            report.errors.append("all feeds failed")  # an outage is not routine
        report.errors += [
            f"feed {sid}: {r.error}" for sid, r in results.items() if r.status == "error"
        ]
        report.new_articles = int(
            session.scalar(
                select(func.count()).select_from(Article).where(Article.id > marks["article"])
            )
            or 0
        )

    touched_stories: dict[int, np.ndarray] = {}
    fresh_embeddings: dict[int, np.ndarray] = {}

    def cluster() -> None:
        try:
            assign_pending(
                session,
                should_stop=lambda: late(CLUSTER_RESERVE_S),
                touched=touched_stories,
                embeddings=fresh_embeddings,
                notes=report.notes,
            )
            left = int(
                session.scalar(
                    select(func.count())
                    .select_from(Article)
                    .where(Article.story_id.is_(None), Article.embedding.is_not(None))
                )
                or 0
            )
            if left:
                report.skipped.append(f"cluster: {left} articles left for the next cycle")
                log.warning("cluster: %d articles left for the next cycle", left)
        except Exception:
            session.rollback()  # a failed transaction could not even run the count below
            raise
        finally:  # a late failure must not hide the stories already created
            report.new_stories = int(
                session.scalar(
                    select(func.count()).select_from(Story).where(Story.id > marks["story"])
                )
                or 0
            )

    def enrich() -> None:
        cutoff = datetime.now(UTC) - timedelta(hours=ENRICH_WINDOW_HOURS)
        story_ids = enrich_candidates(session, cutoff, settings.enrich_limit, trusted)
        for n, story_id in enumerate(story_ids):
            if late():
                report.skipped.append(
                    f"enrich: {len(story_ids) - n} of {len(story_ids)} stories not tried"
                )
                log.warning("enrich: deadline passed, %d stories not tried", len(story_ids) - n)
                break
            if n and n % 10 == 0:
                log.info("enrich: %d of %d stories", n, len(story_ids))
            report.enrich_attempted += 1
            try:
                report.enriched += int(enrich_story(session, provider, story_id, trusted))
            except Exception as exc:  # noqa: BLE001 - provider errors come in many shapes
                session.rollback()
                # type only: never echo exception text, it may carry URLs or provider details
                report.errors.append(f"{ENRICH_ERROR_PREFIX}{story_id}: {type(exc).__name__}")

    stage("ingest", ingest)

    def normalize() -> None:
        normalize_pending(session, {s.id: s for s in sources})

    def embed() -> None:
        embed_pending(session, fresh_embeddings)

    stage("normalize", normalize)
    stage("embed", embed)

    def topics() -> None:
        # the stories the clustering wrote, with their centroid in memory (Task 29)
        classify_recent(session, only=touched_stories)

    def retain() -> None:
        # articles that never joined a story are only "loose" when embedding and clustering did
        # their work this cycle; after a failure or a backlog they are waiting, not abandoned
        clustered = not any(
            e.startswith(("stage normalize", "stage embed", "stage cluster")) for e in report.errors
        ) and not any(sk.startswith("cluster") for sk in report.skipped)
        at = datetime.now(UTC)
        delete_rows = settings.prune_mode == "delete"
        if delete_rows and (held := _retention_held(session, report, at)):
            report.skipped.append(f"retention: nothing deleted, {held}")
            log.warning("retention: nothing deleted, %s", held)
            delete_rows = False
        result = prune(
            session,
            at,
            settings.retention_rules,
            delete_rows=delete_rows,
            delete_loose=clustered,
            still_locked=lock_ok,
        )
        if not clustered:
            log.warning("retention: stories and loose articles kept, clustering did not finish")
        report.retention = result.as_dict()
        log.info(
            "retention (%s, rules %s): %s",
            settings.prune_mode,
            settings.retention_rules,
            report.retention,
        )

    def publish_snapshots() -> None:
        # a failure here makes the cycle red (the site would serve an old snapshot) but nothing
        # else is lost: the next cycle tries again
        if not (settings.d1_account and settings.d1_database and settings.d1_token):
            raise RuntimeError("publish stage without D1 settings")
        d1 = D1(settings.d1_account, settings.d1_database, settings.d1_token, client)
        at = datetime.now(UTC)
        if not due(d1, at, settings.publish_every_min):
            log.info("publish: the last snapshot is newer than %s min", settings.publish_every_min)
            return
        result = publish(
            session.get_bind(),  # type: ignore[arg-type]
            registry,
            d1,
            at,
            stop=lambda: late(PUBLISH_RESERVE_S),
        )
        if result.partial:
            report.skipped.append("publish: stopped at the deadline, the next cycle continues")
        if result.oversized:
            # the old copy stays in D1: the publish is not as complete as it looks
            report.skipped.append(f"publish: {result.oversized} rows too big, not updated")
        report.published = {
            "oversized": result.oversized,
            "written": result.written,
            "unchanged": result.unchanged,
            "deleted": result.deleted,
            "stories": result.stories,
        }

    stage("cluster", cluster)
    stage("topics", topics, skip_when_late=True)
    stage("enrich", enrich, skip_when_late=True)
    if settings.prune_mode != "off":
        stage("retention", retain, skip_when_late=True)
    # last: a slow publish must never push retention out, and it stops itself before the deadline
    if settings.publish_enabled:
        stage("publish", publish_snapshots, skip_when_late=True)


def run_cycle(
    settings: Settings,
    client: httpx.Client,
    provider: LLMProvider,
    clock: Callable[[], float] = time.monotonic,
) -> CycleReport:
    """One cycle. Never raises for pipeline problems: the report says what happened, partial
    results included."""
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
                    _cycle(
                        session,
                        settings,
                        client,
                        provider,
                        report,
                        lambda: _lock_held(lock_conn),
                        clock,
                    )
            except LockLost:
                report.errors.append("lock lost: cycle stopped")
            except Exception as exc:  # noqa: BLE001 - e.g. an unreadable registry
                report.errors.append(f"cycle aborted: {type(exc).__name__}")
            finally:
                try:
                    lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CYCLE_LOCK_KEY})
                    lock_conn.commit()
                except Exception as exc:  # noqa: BLE001 - connection gone: the lock went with it
                    log.warning("could not release the cycle lock: %s", type(exc).__name__)
    finally:
        engine.dispose()
    return report


def enrich_candidates(
    session: Session, cutoff: datetime, limit: int, trusted: set[str] | None = None
) -> list[int]:
    """The stories that get a summary this cycle: stories of two or more articles (a summary of one
    article is no context) that have no summary yet or whose summary is older than their last
    article. Outdated summaries get at most a third of the slots while stories without one are
    waiting (a long, live story is outdated again every cycle, Task 36); either group takes the
    slots the other leaves. In both, and in the result, the ones with most articles go first (a story many outlets cover is the one the digest
    ranks high and the reader opens), the newest breaking ties. Stories with an up-to-date summary
    are left out so the slots go to work that is needed: before, the 30 biggest stories took them
    every cycle, almost all already summarised, and the stories the digest shows stayed without
    one (Task 32). `trusted` leaves out stories with no article from the curated registry, which
    `enrich_story` never summarises and would hold a slot for ever."""
    query = (
        select(Story.id, Story.article_count, Story.last_published_at)
        .outerjoin(StorySummaryRow, StorySummaryRow.story_id == Story.id)
        .where(Story.last_published_at >= cutoff, Story.article_count >= 2)
        .order_by(Story.article_count.desc(), Story.last_published_at.desc(), Story.id.desc())
        .limit(limit)
    )
    if trusted is not None:
        query = query.where(
            select(Article.id)
            .where(Article.story_id == Story.id, Article.source_id.in_(trusted))
            .exists()
        )
    missing = session.execute(query.where(StorySummaryRow.story_id.is_(None))).all()
    outdated = session.execute(
        query.where(StorySummaryRow.created_at < Story.last_published_at)
    ).all()
    refresh = max((limit + 1) // 3, limit - len(missing))  # rounded: a limit of 2 refreshes 1
    picked = [*outdated[:refresh]]
    picked += missing[: limit - len(picked)]
    picked.sort(key=lambda r: (r.article_count, r.last_published_at, r.id), reverse=True)
    return [r.id for r in picked]


def exit_code(report: CycleReport) -> int:
    """1 when the cycle failed, 0 when it only had routine problems. Routine: a feed that fails
    (the report lists it) and a minority of stories whose summary failed. Not routine: any other
    error (a failed stage or cycle, all feeds down, a lock problem) or most summaries failing."""
    enrich_failures = sum(1 for e in report.errors if e.startswith(ENRICH_ERROR_PREFIX))
    other = [
        e
        for e in report.errors
        if not e.startswith("feed ") and not e.startswith(ENRICH_ERROR_PREFIX)
    ]
    most_failed = enrich_failures > ENRICH_FAIL_RATIO * report.enrich_attempted
    return 1 if other or most_failed else 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    quiet_http_loggers()
    try:
        provider = provider_from_env(os.environ)
    except KeyError as exc:
        print(f"missing environment variable {exc.args[0]}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        settings = Settings.from_env(os.environ)
    except ValueError as exc:  # e.g. a too short NOW_ADMIN_TOKEN: say so instead of a traceback
        print(str(exc), file=sys.stderr)
        return 2
    # no fallback to a local default here: an unset CI secret arrives as an empty string
    if url_from_env(os.environ) is None:
        print("missing environment variable DATABASE_URL", file=sys.stderr)
        return 2
    try:
        with httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}) as client:
            report = run_cycle(settings, client, provider)
    except Exception as exc:  # noqa: BLE001
        # the log of a public repository: the class only, never a message with host, port or user
        print(f"cycle aborted: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(report)))
    return exit_code(report)


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    if threading.active_count() > 1:
        # a feed fetch that never answered was abandoned (Task 27): its thread would keep the
        # process alive after the report is printed, so leave without waiting for it
        os._exit(code)
    raise SystemExit(code)
