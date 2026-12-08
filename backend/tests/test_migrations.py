from sqlalchemy import create_engine, inspect, text

from alembic import command
from tests.conftest import alembic_config

ADMIN = "postgresql+psycopg://now:now@localhost:5432/postgres"
MIG = "postgresql+psycopg://now:now@localhost:5432/now_mig_test"
TABLES = {"sources", "raw_items", "articles", "stories", "story_summaries"}


def test_migration_upgrade_downgrade() -> None:
    admin = create_engine(ADMIN, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS now_mig_test"))
        c.execute(text("CREATE DATABASE now_mig_test"))
    cfg = alembic_config(MIG)
    eng = create_engine(MIG)
    command.upgrade(cfg, "head")
    assert TABLES <= set(inspect(eng).get_table_names())
    with eng.connect() as c:
        assert c.execute(text("select 1 from pg_extension where extname='vector'")).scalar() == 1
    command.downgrade(cfg, "base")
    assert TABLES.isdisjoint(set(inspect(eng).get_table_names()))
    eng.dispose()
