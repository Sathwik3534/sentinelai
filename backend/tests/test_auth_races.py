"""Attackers send requests in parallel, so the login checks have to hold in parallel too."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import RefreshToken, User
from app.routers import auth
from tests.conftest import CSRF, EMAIL, MAILS, PASSWORD, newest_code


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


def ask_for_a_code(client):
    r = client.post("/api/auth/register", json={"email": EMAIL, "password": PASSWORD})
    return {"ticket": r.json()["ticket"], "code": newest_code()}


def test_code_works_only_once_in_parallel(client, monkeypatch):
    right, all_have_checked = ask_for_a_code(client), threading.Barrier(5)

    def everyone_sees_that_it_is_right(*_):
        all_have_checked.wait(timeout=10)
        return True

    monkeypatch.setattr(auth, "verify_password", everyone_sees_that_it_is_right)
    codes = in_parallel(5, lambda: client.post("/api/auth/confirm", json=right).status_code)
    assert sorted(codes) == [201] + [410] * 4
    with SessionLocal() as db:
        assert len(db.scalars(select(User)).all()) == 1


def test_code_guess_limit_holds_in_parallel(client, monkeypatch):
    guesses = []

    def slow_wrong_code(*_):
        guesses.append(1)
        time.sleep(0.3)
        return False

    guess = ask_for_a_code(client)
    monkeypatch.setattr(auth, "verify_password", slow_wrong_code)
    codes = in_parallel(30, lambda: client.post("/api/auth/confirm", json=guess).status_code)
    assert len(guesses) == 5
    assert codes.count(400) == 4 and codes.count(410) == 26


def test_mail_limit_holds_in_parallel(client):
    codes = in_parallel(20, lambda: client.post("/api/auth/forgot", json={"email": EMAIL}).status_code)
    assert codes.count(202) == len(MAILS) == 3


def test_a_login_on_its_way_cannot_outlive_a_new_password(client, registered, monkeypatch):
    # Someone knows the old password. Their login has just checked it when the owner sets a new one.
    ticket = client.post("/api/auth/forgot", json={"email": EMAIL}).json()["ticket"]
    new = {"ticket": ticket, "code": newest_code(), "password": "a-new-one-for-2027"}
    check, overtaken = auth.verify_password, []

    def checked_just_before(password, password_hash):
        ok = check(password, password_hash)
        if password == PASSWORD:
            overtaken.append(client.post("/api/auth/reset", json=new).status_code)
        return ok

    monkeypatch.setattr(auth, "verify_password", checked_just_before)
    monkeypatch.setattr(auth, "needs_rehash", lambda _: True)  # then the login also saves a hash of the old password
    old = client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert (overtaken, old.status_code) == ([204], 401)
    monkeypatch.undo()
    codes = [
        client.post("/api/auth/login", json={"email": EMAIL, "password": p}).status_code
        for p in (PASSWORD, new["password"])
    ]
    assert codes == [401, 200]


def test_successful_logins_do_not_use_up_the_limit(client, registered):
    for _ in range(25):  # more than both limits (5 per email, 20 per address)
        assert client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 200
