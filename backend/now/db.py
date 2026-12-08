import os

from sqlalchemy import Engine, create_engine

DEFAULT_URL = "postgresql+psycopg://now:now@localhost:5432/now"


def get_engine(url: str | None = None) -> Engine:
    return create_engine(url or os.environ.get("DATABASE_URL", DEFAULT_URL), pool_pre_ping=True)
