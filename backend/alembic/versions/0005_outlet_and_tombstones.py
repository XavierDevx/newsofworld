"""sources.outlet and the deleted_urls tombstones (Task 27)

Backward compatible on purpose: one nullable column and one new table, so the worker of the
previous release keeps working after this migration is applied.

Revision ID: 0005
"""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.add_column("sources", sa.Column("outlet", sa.String(64), nullable=True))
    op.create_table(
        "deleted_urls",
        sa.Column("url_hash", sa.LargeBinary(), primary_key=True),
        sa.Column(
            "deleted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_deleted_urls_deleted_at", "deleted_urls", ["deleted_at"])


def downgrade() -> None:
    op.drop_index("ix_deleted_urls_deleted_at", table_name="deleted_urls")
    op.drop_table("deleted_urls")
    op.drop_column("sources", "outlet")
