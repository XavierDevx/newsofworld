"""stories.topic, topic_score and chile: the section filter (Task 13)

Revision ID: 0004
"""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.add_column("stories", sa.Column("topic", sa.String(16), nullable=True))
    op.add_column("stories", sa.Column("topic_score", sa.Float(), nullable=True))
    op.add_column("stories", sa.Column("chile", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("stories", "chile")
    op.drop_column("stories", "topic_score")
    op.drop_column("stories", "topic")
