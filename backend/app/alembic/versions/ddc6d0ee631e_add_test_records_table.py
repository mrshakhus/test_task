"""Add test records table

Revision ID: ddc6d0ee631e
Revises:
Create Date: 2026-11-30 21:38:46.203422

"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "ddc6d0ee631e"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "test_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("test_records")
