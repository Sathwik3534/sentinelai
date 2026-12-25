"""Migrations change the only copy of everyone's data, so most of these check what must not get lost."""

import os
import sqlite3
from contextlib import closing

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.main import app

# A database from before migrations existed, exactly as create_all() built it. Don't update this when models change.
OLD_DATABASE = """
CREATE TABLE users (
    id VARCHAR(36) NOT NULL, email VARCHAR(320) NOT NULL, password_hash VARCHAR(255) NOT NULL,
    is_active BOOLEAN NOT NULL, created_at DATETIME NOT NULL, PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE TABLE refresh_tokens (
    id VARCHAR(36) NOT NULL, user_id VARCHAR(36) NOT NULL, token_hash VARCHAR(64) NOT NULL,
    family_id VARCHAR(36) NOT NULL, expires_at DATETIME NOT NULL, created_at DATETIME NOT NULL,
    revoked_at DATETIME, replaced_by VARCHAR(36), user_agent VARCHAR(255), PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_refresh_tokens_user_id ON refresh_tokens (user_id);
CREATE INDEX ix_refresh_tokens_family_id ON refresh_tokens (family_id);
CREATE UNIQUE INDEX ix_refresh_tokens_token_hash ON refresh_tokens (token_hash);
INSERT INTO users VALUES ('u1', 'old@example.com', 'password-hash', 1, '2026-12-19');
INSERT INTO refresh_tokens VALUES ('t1', 'u1', 'token-hash', 'f1', '2027-01-01', '2026-12-19', NULL, NULL, NULL);
"""


@pytest.fixture
def empty_db(tmp_path, monkeypatch):
    path = tmp_path / "app.db"
    monkeypatch.setenv("SENTINEL_DATABASE_URL", f"sqlite:///{path.as_posix()}")
    return path


@pytest.fixture
def old_db(empty_db):
    with closing(sqlite3.connect(empty_db)) as conn:
        conn.executescript(OLD_DATABASE)
    return empty_db


@pytest.fixture
def add_migration(tmp_path):
    """Puts a throwaway migration on top of the real ones, to see how our setup treats it."""

    def add(body):
        config = Config("alembic.ini")
        head = ScriptDirectory.from_config(config).get_current_head()
        (tmp_path / "throwaway.py").write_text(
            "import sqlalchemy as sa\nfrom alembic import op\n"
            f"revision, down_revision = 'throwaway', {head!r}\ndef upgrade():\n    {body}\n"
        )
        config.set_main_option("version_locations", f"%(here)s/migrations/versions{os.pathsep}{tmp_path}")
        return config

    return add


def rows(path, table):
    with closing(sqlite3.connect(path)) as conn:
        return conn.execute(f"SELECT * FROM {table}").fetchall()  # noqa: S608  (table names are fixed above)


def everything_in(path):
    with closing(sqlite3.connect(path)) as conn:
        return list(conn.iterdump())


def test_every_model_change_has_a_migration(empty_db):
    command.upgrade(Config("alembic.ini"), "head")
    command.check(Config("alembic.ini"))  # raises if the models and the migrated tables differ


def test_downgrade_and_upgrade_again(empty_db):
    command.upgrade(Config("alembic.ini"), "head")
    command.downgrade(Config("alembic.ini"), "base")
    assert "CREATE TABLE users" not in "".join(everything_in(empty_db))
    command.upgrade(Config("alembic.ini"), "head")
    command.check(Config("alembic.ini"))


def test_database_from_before_migrations_keeps_its_data(old_db):
    users, sessions = rows(old_db, "users"), rows(old_db, "refresh_tokens")
    command.upgrade(Config("alembic.ini"), "head")
    assert (rows(old_db, "users"), rows(old_db, "refresh_tokens")) == (users, sessions)
    command.check(Config("alembic.ini"))


def test_rebuilding_users_keeps_sessions(old_db, add_migration):
    # SQLite changes a column by copying the table and dropping the old one. That drop must not cascade.
    sessions = rows(old_db, "refresh_tokens")
    command.upgrade(
        add_migration("with op.batch_alter_table('users') as t: t.alter_column('email', type_=sa.String(500))"), "head"
    )
    assert "email VARCHAR(500)" in "".join(everything_in(old_db))
    assert rows(old_db, "refresh_tokens") == sessions


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ("op.drop_table('refresh_tokens'); op.execute('INSERT INTO no_such_table VALUES (1)')", "no_such_table"),
        ("op.execute('DELETE FROM users')", "refresh_tokens"),  # leaves sessions that belong to nobody
    ],
    ids=["crashes_half_way", "leaves_orphans"],
)
def test_bad_migration_changes_nothing(old_db, add_migration, body, error):
    before = everything_in(old_db)
    with pytest.raises(Exception, match=error):
        command.upgrade(add_migration(body), "head")
    assert everything_in(old_db) == before


def test_migration_errors_hide_personal_data(old_db, add_migration):
    body = "op.get_bind().execute(sa.text('UPDATE users SET id = NULL WHERE email = :e'), {'e': 'old@example.com'})"
    with pytest.raises(Exception, match="NOT NULL") as error:
        command.upgrade(add_migration(body), "head")
    assert "old@example.com" not in str(error.value)


def test_app_refuses_to_start_on_unmigrated_database(old_db, monkeypatch):
    monkeypatch.setattr("app.db.engine", create_engine(f"sqlite:///{old_db.as_posix()}", poolclass=NullPool))
    with pytest.raises(RuntimeError, match="alembic upgrade head"), TestClient(app):
        pass
