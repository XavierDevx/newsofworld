"""align the schema with the models: NOT NULL timestamps, index on stories.last_published_at

Revision ID: 0003
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"

_TIMESTAMPS = (
    ("raw_items", "fetched_at"),
    ("articles", "fetched_at"),
    ("story_summaries", "created_at"),
)


def upgrade() -> None:
    for table, column in _TIMESTAMPS:
        op.execute(f"UPDATE {table} SET {column} = now() WHERE {column} IS NULL")
        op.alter_column(table, column, existing_type=sa.DateTime(timezone=True), nullable=False)
    op.create_index("ix_stories_last_published_at", "stories", ["last_published_at"])


def downgrade() -> None:
    op.drop_index("ix_stories_last_published_at", table_name="stories")
    for table, column in _TIMESTAMPS:
        op.alter_column(table, column, existing_type=sa.DateTime(timezone=True), nullable=True)
