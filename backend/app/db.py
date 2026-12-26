from collections.abc import Generator
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DatabaseSettings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str, read_only: bool = False) -> Engine:
    if url.startswith("sqlite:///") and ":memory:" not in url:
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        url,
        # SQLite lets one writer in at a time. The others wait up to 30 seconds for their turn.
        connect_args={"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {},
        hide_parameters=True,  # errors get logged, and the values include emails and password hashes
    )

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn: DBAPIConnection, _: object) -> None:  # enforce FKs, better concurrency
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            if read_only:
                cur.execute("PRAGMA query_only=ON")
            cur.close()

    return engine


engine = _make_engine(DatabaseSettings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
# For the chat helper. It has connections of its own, on which SQLite refuses every change.
read_only_engine = _make_engine(DatabaseSettings().database_url, read_only=True)


def check_migrations() -> None:
    """Refuse to start on a database that doesn't match this code."""
    expected = ScriptDirectory.from_config(Config(Path(__file__).parents[1] / "alembic.ini")).get_heads()
    with engine.connect() as conn:
        actual = MigrationContext.configure(conn).get_current_heads()
    if set(actual) != set(expected):
        raise RuntimeError("The database doesn't match this version of the app. Run: alembic upgrade head")


def get_db() -> Generator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_read_only_db() -> Generator[Session]:
    with Session(read_only_engine) as db:
        yield db
