"""Attackers send requests in parallel, so the login checks have to hold in parallel too."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import RefreshToken
from app.routers import auth
from tests.conftest import CSRF, EMAIL, PASSWORD


def in_parallel(times, call):
    with ThreadPoolExecutor(times) as pool:
        return [job.result() for job in [pool.submit(call) for _ in range(times)]]


def test_refresh_token_works_only_once_in_parallel(client, registered, monkeypatch):
    client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    stolen = client.cookies["sentinel_rt"]

    # Hold every request right after it saw "this token is unused", until all 8 have seen it.
    all_have_checked, clock, waited = threading.Barrier(8), auth.utcnow, threading.local()

    def clock_that_waits():
        if not hasattr(waited, "done"):
            waited.done = True
            all_have_checked.wait(timeout=10)
        return clock()

    monkeypatch.setattr(auth, "utcnow", clock_that_waits)
    device = partial(TestClient, app, base_url="http://localhost", cookies={"sentinel_rt": stolen})
    codes = in_parallel(8, lambda: device().post("/api/auth/refresh", headers=CSRF).status_code)
    assert sorted(codes) == [200] + [401] * 7
    with SessionLocal() as db:  # the other 7 look like theft, so the winner's new token has to die as well
        assert db.scalars(select(RefreshToken).where(RefreshToken.revoked_at.is_(None))).all() == []


def test_password_guess_limit_holds_in_parallel(client, registered, monkeypatch):
    guesses = []

    def slow_wrong_password(*_):
        guesses.append(1)
        time.sleep(0.3)
        return False

    monkeypatch.setattr(auth, "verify_password", slow_wrong_password)
    codes = in_parallel(
        30, lambda: client.post("/api/auth/login", json={"email": EMAIL, "password": "wrong-password"}).status_code
    )
    assert len(guesses) == 5
    assert codes.count(429) == 25


def test_successful_logins_do_not_use_up_the_limit(client, registered):
    for _ in range(25):  # more than both limits (5 per email, 20 per address)
        assert client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 200
