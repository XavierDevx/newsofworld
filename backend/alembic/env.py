import os

from sqlalchemy import create_engine

from alembic import context
from now.db import normalize_url
from now.models import Base

config = context.config
url = config.get_main_option("sqlalchemy.url") or os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://now:now@localhost:5432/now"
)

with create_engine(normalize_url(url)).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
