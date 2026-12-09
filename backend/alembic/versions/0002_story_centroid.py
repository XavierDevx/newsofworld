"""story centroid for incremental clustering

Revision ID: 0002
"""

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.add_column("stories", sa.Column("centroid", Vector(384)))
    op.add_column(
        "stories", sa.Column("article_count", sa.Integer, nullable=False, server_default="0")
    )
    op.add_column("stories", sa.Column("last_published_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    for c in ("last_published_at", "article_count", "centroid"):
        op.drop_column("stories", c)
