import os
import re
from collections.abc import Mapping

from sqlalchemy import Engine, create_engine

DEFAULT_URL = "postgresql+psycopg://now:now@localhost:5432/now"


_POSTGRES_SCHEME = re.compile(r"^(?:postgres|postgresql)(?:\+psycopg2?)?://", re.IGNORECASE)


def normalize_url(url: str) -> str:
    """Hosts hand out `postgres://` or `postgresql://` (and a pasted secret may carry stray
    whitespace); SQLAlchemy would then look for psycopg2, and only psycopg 3 is installed.
    Only the scheme is touched, and other drivers are left alone."""
    url = url.strip()
    return _POSTGRES_SCHEME.sub("postgresql+psycopg://", url, count=1)


def url_from_env(env: Mapping[str, str]) -> str | None:
    """The database URL, preferring the direct (not pooled) one. `neon env pull` writes both:
    DATABASE_URL is the pooled string (PgBouncer, transaction mode) and DATABASE_URL_UNPOOLED the
    direct one. This app needs a session (the worker's advisory lock lives across transactions, the
    migrations use session state), so the direct one wins when both are set. Empty counts as unset
    (an unset CI secret arrives as an empty string)."""
    for name in ("DATABASE_URL_UNPOOLED", "DATABASE_URL"):
        value = (env.get(name) or "").strip()
        if value:
            return value
    return None


def get_engine(url: str | None = None) -> Engine:
    return create_engine(
        normalize_url(url or url_from_env(os.environ) or DEFAULT_URL), pool_pre_ping=True
    )


# pg advisory lock: one writer of stories at a time (a worker cycle, or a purge)
CYCLE_LOCK_KEY = 7_204_001
