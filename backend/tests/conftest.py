import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SENTINEL_JWT_SECRET"] = "test-secret-" + "x" * 40
os.environ["SENTINEL_AUDIT_KEY"] = "test-audit-key-" + "x" * 40
os.environ["SENTINEL_DATABASE_URL"] = "sqlite:///./data/test.db"
os.environ["SENTINEL_COOKIE_SECURE"] = "false"  # TestClient talks plain http
os.environ["ANTHROPIC_API_KEY"] = ""  # tests must never spend money

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app
from app.routers import auth as auth_router


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    for leftover in Path("data").glob("test.db*"):
        leftover.unlink()
    command.upgrade(Config("alembic.ini"), "head")  # the tables production gets, not create_all()


@pytest.fixture(autouse=True)
def fresh_state():
    with engine.begin() as conn:
        sqlite = conn.connection.driver_connection
        sqlite.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_TRIGGER, False)  # the audit log refuses deletes
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
        sqlite.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_TRIGGER, True)
    for lim in (auth_router.login_limiter_email, auth_router.login_limiter_ip, auth_router.register_limiter_ip):
        lim._hits.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app, base_url="http://localhost") as c:
        yield c


CSRF = {"X-Requested-With": "sentinelai"}
EMAIL = "sathwik@example.com"
PASSWORD = "correct-horse-battery"
TARGET = "juice-shop:3000"


def sign_in(client, email):
    """Creates an account and returns the headers for its requests."""
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    token = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    client.cookies.clear()  # everyone has a browser of their own
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def alice(client):
    return sign_in(client, "alice@example.com")


@pytest.fixture
def mallory(client):
    return sign_in(client, "mallory@example.com")


@pytest.fixture
def engagement(client, alice):
    r = client.post("/api/engagements", json={"name": "First test", "target": TARGET}, headers=alice)
    assert r.status_code == 201
    return r.json()


@pytest.fixture
def registered(client):
    r = client.post("/api/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 201
    return r.json()
