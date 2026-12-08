"""Runtime settings, read from the environment. Secrets (LLM keys) are NOT kept here."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from now.db import DEFAULT_URL

DEFAULT_SOURCES = Path(__file__).resolve().parents[2] / "sources" / "sources.yaml"


@dataclass(frozen=True)
class Settings:
    database_url: str = DEFAULT_URL
    sources_path: Path = DEFAULT_SOURCES
    domain_interval_s: float = 1.0
    enrich_limit: int = 30
    admin_token: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        return cls(
            database_url=env.get("DATABASE_URL", DEFAULT_URL),
            sources_path=Path(env.get("NOW_SOURCES", str(DEFAULT_SOURCES))),
            domain_interval_s=float(env.get("NOW_DOMAIN_INTERVAL_S", "1.0")),
            enrich_limit=int(env.get("NOW_ENRICH_LIMIT", "30")),
            admin_token=env.get("NOW_ADMIN_TOKEN") or None,
        )
