import os
import re

from sqlalchemy import Engine, create_engine

DEFAULT_URL = "postgresql+psycopg://now:now@localhost:5432/now"


_POSTGRES_SCHEME = re.compile(r"^(?:postgres|postgresql)(?:\+psycopg2?)?://", re.IGNORECASE)


def normalize_url(url: str) -> str:
    """Hosts hand out `postgres://` or `postgresql://` (and a pasted secret may carry stray
    whitespace); SQLAlchemy would then look for psycopg2, and only psycopg 3 is installed.
    Only the scheme is touched, and other drivers are left alone."""
    url = url.strip()
    return _POSTGRES_SCHEME.sub("postgresql+psycopg://", url, count=1)


def get_engine(url: str | None = None) -> Engine:
    return create_engine(
        normalize_url(url or os.environ.get("DATABASE_URL", DEFAULT_URL)), pool_pre_ping=True
    )
