"""Runtime settings, read from the environment. Secrets (LLM keys) are NOT kept here."""

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from now.db import DEFAULT_URL, url_from_env
from now.retention import DEFAULT_RULES, Rule, parse_rules

MIN_ADMIN_TOKEN_CHARS = 16
# The clustering stage stops 240 s before the deadline (worker.CLUSTER_RESERVE_S): a deadline at or
# below that would make clustering never run, with no error to say why.
MIN_CYCLE_DEADLINE_S = 300.0
DEFAULT_SOURCES = Path(__file__).resolve().parents[2] / "sources" / "sources.yaml"


@dataclass(frozen=True)
class Settings:
    database_url: str = DEFAULT_URL
    sources_path: Path = DEFAULT_SOURCES
    domain_interval_s: float = 1.0
    fetch_workers: int = 8
    enrich_limit: int = 30
    # the workflow kills the job at 45 minutes (setup included) and a killed cycle prints no report: past this
    # many seconds since the cycle began nothing new is started and the report says what was left
    cycle_deadline_s: float = 38 * 60.0
    # how long stories are kept by number of outlets, and what the worker does about it: "report"
    # (default) only counts what would be deleted, "delete" deletes it, "off" does nothing
    retention_rules: tuple[Rule, ...] = DEFAULT_RULES
    prune_mode: str = "report"
    admin_token: str | None = field(default=None, repr=False)
    trusted_proxy_hops: int = 0
    # seconds the API keeps a ranked list before reading the database again (0 = never). The worker
    # writes once an hour, so an hour is the longest a list can be stale (Task 30, 32)
    api_cache_s: float = 3600.0
    # Task 33: snapshots for the public site in Cloudflare D1. Off unless all three D1 values are
    # set; `publish_every_min` is the shortest time between two snapshots (each one reads the
    # database, so it is what keeps the Neon transfer inside its allowance)
    d1_account: str | None = None
    d1_database: str | None = None
    d1_token: str | None = field(default=None, repr=False)
    publish_every_min: float = 60.0

    @property
    def publish_enabled(self) -> bool:
        return bool(self.d1_account and self.d1_database and self.d1_token)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        token = env.get("NOW_ADMIN_TOKEN") or None
        if token is not None and len(token) < MIN_ADMIN_TOKEN_CHARS:
            raise ValueError(
                f"NOW_ADMIN_TOKEN must have at least {MIN_ADMIN_TOKEN_CHARS} characters"
            )
        deadline = float(env.get("NOW_CYCLE_DEADLINE_S", str(38 * 60)))
        if not math.isfinite(deadline) or deadline < MIN_CYCLE_DEADLINE_S:
            raise ValueError(
                f"NOW_CYCLE_DEADLINE_S must be a finite number of at least {MIN_CYCLE_DEADLINE_S:.0f} seconds"
            )
        interval = float(env.get("NOW_DOMAIN_INTERVAL_S", "1.0"))
        if not math.isfinite(interval) or interval < 0:
            raise ValueError("NOW_DOMAIN_INTERVAL_S must be a finite number of seconds, 0 or more")
        enrich_limit = int(env.get("NOW_ENRICH_LIMIT", "30"))
        if enrich_limit < 0:
            raise ValueError("NOW_ENRICH_LIMIT must be 0 or more")
        workers = int(env.get("NOW_FETCH_WORKERS", "8"))
        if workers < 1:  # never zero threads: one, and say so
            logging.getLogger("now.config").warning("NOW_FETCH_WORKERS=%d raised to 1", workers)
            workers = 1
        retention = (env.get("NOW_RETENTION") or "").strip()
        prune_mode = (env.get("NOW_PRUNE") or "report").strip().lower()
        if prune_mode not in ("off", "report", "delete"):
            raise ValueError("NOW_PRUNE must be off, report or delete")
        api_cache_s = float(env.get("NOW_API_CACHE_S", "3600"))
        if not math.isfinite(api_cache_s) or api_cache_s < 0:
            raise ValueError("NOW_API_CACHE_S must be a number of seconds, 0 or more")
        publish_every = float(env.get("NOW_PUBLISH_EVERY_MIN") or "60")
        if not math.isfinite(publish_every) or publish_every < 0:
            raise ValueError("NOW_PUBLISH_EVERY_MIN must be a number of minutes, 0 or more")
        return cls(
            database_url=url_from_env(env) or DEFAULT_URL,
            sources_path=Path(env.get("NOW_SOURCES", str(DEFAULT_SOURCES))),
            domain_interval_s=interval,
            fetch_workers=workers,
            enrich_limit=enrich_limit,
            cycle_deadline_s=deadline,
            retention_rules=parse_rules(retention) if retention else DEFAULT_RULES,
            prune_mode=prune_mode,
            admin_token=token,
            trusted_proxy_hops=max(0, int(env.get("NOW_TRUSTED_PROXY_HOPS", "0"))),
            api_cache_s=api_cache_s,
            d1_account=(env.get("CLOUDFLARE_ACCOUNT_ID") or "").strip() or None,
            d1_database=(env.get("CLOUDFLARE_D1_DATABASE_ID") or "").strip() or None,
            d1_token=(env.get("CLOUDFLARE_D1_TOKEN") or "").strip() or None,
            publish_every_min=publish_every,
        )


def quiet_http_loggers() -> None:
    """httpx and httpcore log every request URL at INFO, and feed URLs of imported sources can
    carry tokens: keep them at WARNING whatever the root logger level is."""
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
