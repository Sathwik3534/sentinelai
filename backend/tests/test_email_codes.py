"""Codes by mail: they prove that an address belongs to the person, and they replace a forgotten password.

A mistake here gives away accounts, so most of these tests play the attacker.
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import mail
from app.db import SessionLocal
from app.models import EmailCode, User
from app.routers import auth
from tests.conftest import CSRF, EMAIL, MAILS, PASSWORD, code_in, create_account, newest_code

NEW_PASSWORD = "a-new-one-for-2027"
WRONG = "2222-2222"


def register(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/register", json={"email": email, "password": password})


def confirm(client, ticket, code):
    return client.post("/api/auth/confirm", json={"ticket": ticket, "code": code})


def forgot(client, email=EMAIL):
    return client.post("/api/auth/forgot", json={"email": email})


def reset(client, ticket, code, password=NEW_PASSWORD):
    return client.post("/api/auth/reset", json={"ticket": ticket, "code": code, "password": password})


def login(client, password, email=EMAIL):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def saved(table):
    with SessionLocal() as db:
        return db.scalars(select(table)).all()


# ---------- creating an account ----------


def test_an_account_needs_the_code_from_the_mail(client):
    asked = register(client, "  Sathwik@Example.COM ")
    assert asked.status_code == 202
    assert saved(User) == [] and login(client, PASSWORD).status_code == 401
    assert [to for to, _, _ in MAILS] == [EMAIL]

    made = confirm(client, asked.json()["ticket"], newest_code())
    assert made.status_code == 201 and made.json()["email"] == EMAIL
    assert "password" not in made.text.lower()
    assert login(client, PASSWORD).status_code == 200


def test_nobody_learns_that_an_address_has_an_account(client, registered):
    MAILS.clear()
    new, taken = register(client, "new@example.com"), register(client, EMAIL)
    assert new.status_code == taken.status_code == 202
    assert new.json() | {"ticket": 0} == taken.json() | {"ticket": 0}
    # Only the owner of the address does, and nothing happens to the account
    assert [to for to, _, _ in MAILS] == ["new@example.com", EMAIL]
    assert "already have" in MAILS[1][1] and not code_in(MAILS[1][2])
    for _ in range(6):
        a, b = (confirm(client, r.json()["ticket"], WRONG) for r in (new, taken))
        assert (a.status_code, a.json()) == (b.status_code, b.json())
    assert login(client, PASSWORD).status_code == 200


def test_a_stranger_who_signs_up_with_my_address_gets_nothing(client):
    theirs = register(client, password="the-strangers-password").json()["ticket"]
    in_my_mail = newest_code()
    mine = register(client).json()["ticket"]

    # Their code sits in my mailbox. Mine doesn't help them either, because it belongs to my browser.
    assert confirm(client, theirs, newest_code()).status_code == 400
    assert confirm(client, mine, in_my_mail).status_code == 400
    assert confirm(client, mine, newest_code()).status_code == 201
    assert confirm(client, theirs, in_my_mail).status_code == 410
    assert login(client, "the-strangers-password").status_code == 401
    assert login(client, PASSWORD).status_code == 200


def test_two_sign_ups_that_cross_make_one_account(client):
    ticket = register(client).json()["ticket"]
    code = newest_code()
    with SessionLocal() as db:  # the other one was faster, after our look into the database
        db.add(User(email=EMAIL, password_hash="x"))
        db.commit()
    assert confirm(client, ticket, code).status_code == 409
    assert [user.password_hash for user in saved(User)] == ["x"]


# ---------- the code ----------


@pytest.mark.parametrize("typed", [str, str.lower, lambda c: c.replace("-", ""), lambda c: f" {c[:2]} {c[2:]} "])
def test_a_code_can_be_typed_in_many_ways(client, typed):
    ticket = register(client).json()["ticket"]
    assert confirm(client, ticket, typed(newest_code())).status_code == 201


def test_a_code_works_only_once(client):
    ticket = register(client).json()["ticket"]
    code = newest_code()
    assert [confirm(client, ticket, code).status_code for _ in range(2)] == [201, 410]


def test_five_wrong_tries_end_a_code(client):
    ticket = register(client).json()["ticket"]
    code = newest_code()
    too_short = confirm(client, ticket, "22")  # not even a code, so it doesn't count
    assert too_short.status_code == 422 and too_short.json()["detail"][0]["msg"] == "A code has 8 characters"
    assert [confirm(client, ticket, WRONG).status_code for _ in range(5)] == [400, 400, 400, 400, 410]
    assert confirm(client, ticket, code).status_code == 410
    assert saved(User) == []


def test_a_code_ends_after_ten_minutes(client, monkeypatch):
    ticket, now = register(client).json()["ticket"], auth.utcnow()
    code = newest_code()
    monkeypatch.setattr(auth, "utcnow", lambda: now + timedelta(minutes=10, seconds=1))
    assert confirm(client, ticket, code).status_code == 410
    forgot(client, "someone@example.com")
    assert [row.email for row in saved(EmailCode)] == ["someone@example.com"]  # and the old one is thrown away


def test_a_code_is_only_good_for_what_it_was_made_for(client, registered):
    for_reset = forgot(client).json()["ticket"]
    assert confirm(client, for_reset, newest_code()).status_code == 410
    for_register = register(client, "new@example.com").json()["ticket"]
    assert reset(client, for_register, newest_code()).status_code == 410
    assert login(client, PASSWORD).status_code == 200


def test_a_stolen_database_gives_no_codes_away(client):
    ticket = register(client).json()["ticket"]
    code = newest_code().replace("-", "")
    (row,) = saved(EmailCode)
    everything = " ".join(str(value) for value in vars(row).values())
    for secret in (ticket, code, PASSWORD):
        assert secret not in everything
    assert row.code_hash.startswith("$argon2id$")  # a fast hash of eight characters could be guessed


# ---------- a forgotten password ----------


def test_a_forgotten_password_can_be_replaced(client, registered):
    asked = forgot(client)
    assert asked.status_code == 202
    assert login(client, PASSWORD).status_code == 200  # until the code comes back, nothing changes
    assert reset(client, asked.json()["ticket"], newest_code()).status_code == 204
    assert login(client, PASSWORD).status_code == 401
    assert login(client, NEW_PASSWORD).status_code == 200


def test_forgot_does_not_tell_who_has_an_account(client, registered):
    MAILS.clear()
    known, unknown = forgot(client), forgot(client, "nobody@example.com")
    assert known.status_code == unknown.status_code == 202
    assert known.json() | {"ticket": 0} == unknown.json() | {"ticket": 0}
    assert [to for to, _, _ in MAILS] == [EMAIL, "nobody@example.com"]
    assert "no" in MAILS[1][1].lower().split() and not code_in(MAILS[1][2])
    for _ in range(6):
        a, b = (reset(client, r.json()["ticket"], WRONG) for r in (known, unknown))
        assert (a.status_code, a.json()) == (b.status_code, b.json())


def test_both_cases_take_the_same_work(client, registered, monkeypatch):
    # A password hash takes far longer than anything else, so one more or less could be measured from outside
    hashes, hash_password = [], auth.hash_password
    monkeypatch.setattr(auth, "hash_password", lambda secret: hashes.append(1) or hash_password(secret))
    work = []
    for ask in (register, forgot):
        for email in (EMAIL, "nobody@example.com"):
            hashes.clear()
            ask(client, email)
            work.append(len(hashes))
    assert work == [2, 2, 1, 1]


def test_a_new_password_signs_everyone_out(client, registered):
    thief = login(client, PASSWORD).json()["access_token"]
    stolen_cookie = client.cookies["sentinel_rt"]
    client.cookies.clear()
    reset(client, forgot(client).json()["ticket"], newest_code())
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {thief}"}).status_code == 401
    client.cookies.set("sentinel_rt", stolen_cookie, path="/api/auth")
    assert client.post("/api/auth/refresh", headers=CSRF).status_code == 401


def test_a_new_password_ends_all_other_codes(client, registered):
    # Someone had a look into my mailbox and keeps a code for later
    theirs, in_their_hands = forgot(client).json()["ticket"], newest_code()
    assert reset(client, forgot(client).json()["ticket"], newest_code()).status_code == 204
    assert reset(client, theirs, in_their_hands, "the-strangers-password").status_code == 410
    assert login(client, NEW_PASSWORD).status_code == 200


def test_a_password_that_is_too_short_does_not_use_up_the_code(client, registered):
    ticket = forgot(client).json()["ticket"]
    code = newest_code()
    assert reset(client, ticket, code, "short").status_code == 422
    assert reset(client, ticket, code).status_code == 204


def test_a_reset_works_after_too_many_wrong_passwords(client, registered):
    # That's exactly when people need it
    while login(client, "wrong-password-123").status_code != 429:
        pass
    reset(client, forgot(client).json()["ticket"], newest_code())
    assert login(client, NEW_PASSWORD).status_code == 200


def test_the_owner_hears_about_a_new_password(client, registered):
    reset(client, forgot(client).json()["ticket"], newest_code())
    to, subject, text = MAILS[-1]
    assert to == EMAIL and "changed" in subject and not code_in(text)
    assert NEW_PASSWORD not in text


def test_a_new_password_counts_even_if_the_notice_gets_lost(client, registered, monkeypatch):
    ticket, code = forgot(client).json()["ticket"], newest_code()
    monkeypatch.setattr(mail, "send", lambda *_: False)
    assert reset(client, ticket, code).status_code == 204
    assert login(client, NEW_PASSWORD).status_code == 200


# ---------- the mails ----------


def test_nobody_can_fill_a_strangers_mailbox(client, registered):
    MAILS.clear()
    auth.mail_limiter_email._hits.clear()
    for email in (EMAIL, "nobody@example.com"):  # the limit says nothing about accounts either
        answers = [forgot(client, email) for _ in range(5)]
        assert [r.status_code for r in answers] == [202, 202, 202, 429, 429]
        assert int(answers[-1].headers["retry-after"]) > 0
    assert register(client).status_code == 429  # both ways count together
    assert len(MAILS) == 6
    assert forgot(client, "someone-else@example.com").status_code == 202  # refused ones don't use up everyone's limit


def test_nobody_can_use_up_the_mails_of_a_whole_day(client):
    answers = [forgot(client, f"person{n}@example.com").status_code for n in range(12)]
    assert answers == [202] * 10 + [429] * 2
    assert len(MAILS) == 10
    assert len(auth.mail_limiter_email._hits) == 10  # refused ones leave nothing behind that could fill the memory


def test_a_broken_mail_server_is_admitted_and_gives_nothing_away(client, registered, monkeypatch):
    monkeypatch.setattr(mail, "send", lambda *_: False)
    answers = [ask(client, email) for ask in (register, forgot) for email in (EMAIL, "nobody@example.com")]
    assert [r.status_code for r in answers] == [503] * 4
    assert len({r.text for r in answers}) == 1


def test_the_mail_goes_to_the_account_not_to_look_alikes(client):
    # The Kelvin sign turns into a plain k. If it was mailed as typed, the code would go to a stranger's address.
    create_account(client, "kate@example.com")
    forgot(client, "\u212aate@example.com")
    assert MAILS[-1][0] == "kate@example.com"


@pytest.mark.parametrize("headers", [{}, {"Content-Type": "text/plain"}])
@pytest.mark.parametrize("path", ["register", "forgot"])
def test_another_website_cannot_make_the_app_send_mails(client, path, headers):
    # These are the requests that a browser sends to a strange server without asking it first
    body = f'{{"email": "{EMAIL}", "password": "{PASSWORD}"}}'
    assert client.post(f"/api/auth/{path}", content=body, headers=headers).status_code == 422
    assert MAILS == []
