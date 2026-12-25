"""Isolate channels and drafts while keeping existing data in main."""

import sqlalchemy as sa
from alembic import op

revision = "b721ac3d8121"
down_revision = "89dc4957f116"
tables = ("social_consent", "social_connections")


def change_scope(table, upgrade):
    sqlite = op.get_bind().dialect.name == "sqlite"
    old = "uq_" + table + "_owner_provider" if sqlite else table + "_owner_provider_key"
    scoped = "uq_workspace_" + table
    with op.batch_alter_table(
        table, naming_convention={"uq": "uq_%(table_name)s_%(column_0_N_name)s"}
    ) as batch:
        if upgrade:
            batch.add_column(
                sa.Column(
                    "workspace", sa.String(36), nullable=False, server_default="main"
                )
            )
            batch.drop_constraint(old, type_="unique")
            batch.create_unique_constraint(scoped, ["owner", "workspace", "provider"])
            if table == "social_connections":
                batch.create_unique_constraint(
                    "uq_social_identity", ["owner", "provider", "external_id"]
                )
        else:
            batch.drop_constraint(scoped, type_="unique")
            if table == "social_connections":
                batch.drop_constraint("uq_social_identity", type_="unique")
            batch.create_unique_constraint(old, ["owner", "provider"])
            batch.drop_column("workspace")


def upgrade():
    op.create_table(
        "workspaces",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "owner",
            sa.String(36),
            sa.ForeignKey("owners.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("name", sa.String(80), nullable=False),
        sa.UniqueConstraint("owner", "name"),
    )
    for table in ("drafts", "audit_logs"):
        op.add_column(
            table,
            sa.Column(
                "workspace", sa.String(36), nullable=False, server_default="main"
            ),
        )
        op.create_index("ix_" + table + "_workspace", table, ["workspace"])
    for table in tables:
        change_scope(table, True)


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM workspaces")):
        raise RuntimeError("Export and consolidate extra workspaces before downgrade.")
    for table in tables:
        change_scope(table, False)
    for table in ("drafts", "audit_logs"):
        op.drop_index("ix_" + table + "_workspace", table_name=table)
        op.drop_column(table, "workspace")
    op.drop_table("workspaces")
