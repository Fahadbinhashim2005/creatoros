"""Create a shared login budget for the single owner."""

import sqlalchemy as sa
from alembic import op

revision = "a95f130a8c96"
down_revision = "d763579b0c65"
branch_labels = None
depends_on = None


def upgrade():
    table = op.create_table(
        "login_budget",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("minute", sa.BigInteger(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.bulk_insert(table, [{"id": 1, "minute": 0, "attempts": 0}])


def downgrade():
    op.drop_table("login_budget")
