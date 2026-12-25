from alembic import context

import social_models  # noqa: F401
from database import Base, engine

with engine.connect() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata)
    if conn.dialect.name == "sqlite":
        # Batch recreation of the connections table must preserve its child rows.
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            context.run_migrations()
            if conn.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise RuntimeError("Migration failed foreign key validation.")
            conn.commit()
        finally:
            conn.rollback()
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    else:
        with context.begin_transaction():
            context.run_migrations()
