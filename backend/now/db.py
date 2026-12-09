import os

from sqlalchemy import Engine, create_engine

DEFAULT_URL = "postgresql+psycopg://now:now@localhost:5432/now"


def normalize_url(url: str) -> str:
    """Hosts hand out `postgres://` or `postgresql://`; SQLAlchemy would then look for psycopg2,
    and only psycopg 3 is installed. Only the scheme is touched."""
    for scheme in ("postgresql://", "postgres://"):
        if url.startswith(scheme):
            return "postgresql+psycopg://" + url[len(scheme) :]
    return url


def get_engine(url: str | None = None) -> Engine:
    return create_engine(
        normalize_url(url or os.environ.get("DATABASE_URL", DEFAULT_URL)), pool_pre_ping=True
    )
