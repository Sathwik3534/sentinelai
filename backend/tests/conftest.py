import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SENTINEL_JWT_SECRET"] = "test-secret-" + "x" * 40
os.environ["SENTINEL_DATABASE_URL"] = "sqlite:///./data/test.db"
os.environ["SENTINEL_COOKIE_SECURE"] = "false"  # TestClient talks plain http

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app
from app.routers import auth as auth_router


@pytest.fixture(autouse=True)
def fresh_state():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    for lim in (auth_router.login_limiter_email, auth_router.login_limiter_ip, auth_router.register_limiter_ip):
        lim._hits.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


CSRF = {"X-Requested-With": "sentinelai"}
EMAIL = "sathwik@example.com"
PASSWORD = "correct-horse-battery"


@pytest.fixture
def registered(client):
    r = client.post("/api/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 201
    return r.json()
