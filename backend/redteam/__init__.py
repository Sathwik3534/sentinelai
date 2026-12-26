"""Attacks on SentinelAI itself. See docs/RED_TEAM.md. Not part of the app, so it isn't in the Docker image."""

import contextlib
import os
import secrets
import tempfile
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs" / "RED_TEAM.md"
LIST = ROOT / "frontend" / "lib" / "red-team.json"


@contextlib.contextmanager
def throwaway_app() -> Iterator[None]:
    """An empty database and secrets that are worth nothing. Import `app` only in here: it reads them when it loads."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.environ |= {
            "SENTINEL_DATABASE_URL": f"sqlite:///{Path(folder).as_posix()}/range.db",
            "SENTINEL_JWT_SECRET": secrets.token_hex(32),
            "SENTINEL_AUDIT_KEY": secrets.token_hex(32),
            "SENTINEL_LAB_TARGETS": '["juice-shop:3000"]',
        }
        from alembic import command
        from alembic.config import Config

        from app.db import engine, read_only_engine

        command.upgrade(Config(ROOT / "backend" / "alembic.ini"), "head")
        try:
            yield
        finally:
            engine.dispose()  # or Windows won't delete the file
            read_only_engine.dispose()
