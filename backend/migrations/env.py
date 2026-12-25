"""Alembic runs this for every command that touches the database."""

import logging

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.config import DatabaseSettings
from app.db import Base
from app.models import UTCDateTime

logging.basicConfig(level=logging.INFO)  # show which migrations ran

# hide_parameters: errors get logged, and the values include emails and password hashes
engine = create_engine(DatabaseSettings().database_url, poolclass=NullPool, hide_parameters=True)

# shortcut: the PRAGMA and BEGIN lines only work on SQLite, drop them when moving to Postgres
with engine.begin() as connection:
    # SQLite changes a column by copying the table and dropping the original. With foreign keys on,
    # dropping `users` would also delete everything that belongs to a user.
    connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    # All or nothing: Python's sqlite3 doesn't cover CREATE/DROP TABLE with a transaction unless we open one.
    # IMMEDIATE takes the write lock now, so two migrations can't run at once.
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=True,
        # Generated migrations shouldn't import from the app: the app's code changes later, old migrations don't.
        render_item=lambda kind, item, _: (
            "sa.DateTime(timezone=True)" if kind == "type" and isinstance(item, UTCDateTime) else False
        ),
    )
    context.run_migrations()
    if orphans := connection.exec_driver_sql("PRAGMA foreign_key_check").all():
        raise RuntimeError(f"Migration undone: it left rows without an owner in {sorted({row[0] for row in orphans})}")
