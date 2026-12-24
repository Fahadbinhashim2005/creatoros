"""Run from the laptop only. Creates a restricted runtime role in the new database."""

import sqlalchemy as sa
from psycopg import sql

from database import engine


def configure_role(password, save_secret=None):
    if engine.dialect.name != "postgresql":
        raise RuntimeError("A dedicated PostgreSQL database is required.")
    with engine.begin() as connection:
        # Serialize bootstrap in case of an interrupted deployment.
        connection.execute(sa.text("SELECT pg_advisory_xact_lock(2246021)"))
        if connection.scalar(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname='creatoros_app'")
        ):
            raise RuntimeError(
                "Runtime role already exists. Reuse the existing project connection."
            )
        with connection.connection.driver_connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("CREATE ROLE creatoros_app LOGIN PASSWORD {}").format(
                    sql.Literal(password)
                )
            )
            cursor.execute("GRANT USAGE ON SCHEMA public TO creatoros_app")
            cursor.execute(
                "GRANT SELECT, UPDATE (youtube, instagram, version) ON owners TO creatoros_app"
            )
            cursor.execute("GRANT SELECT, INSERT, DELETE ON sessions TO creatoros_app")
            cursor.execute("GRANT SELECT, INSERT, UPDATE ON drafts TO creatoros_app")
            cursor.execute("GRANT SELECT, INSERT ON audit_logs TO creatoros_app")
            cursor.execute("GRANT SELECT, UPDATE ON login_budget TO creatoros_app")

        if save_secret:
            save_secret()
