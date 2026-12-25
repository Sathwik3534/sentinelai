import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal, engine
from app.models import Engagement, User
from app.services import audit


@pytest.fixture
def engagement_id():
    with SessionLocal() as db:
        user = User(email="owner@example.com", password_hash="x")
        db.add(user)
        db.flush()
        engagement = Engagement(owner_id=user.id, name="x", target="juice-shop:3000")
        db.add(engagement)
        db.commit()
        for n in (1, 2, 3, 4):
            audit.record(db, engagement.id, "agent", "tool_call", {"n": n, "text": "héllo"})
        db.commit()
        return engagement.id


def broken_at(engagement_id):
    with SessionLocal() as db:
        return audit.first_broken_entry(db, db.get(Engagement, engagement_id))


def test_untouched_log_is_intact(engagement_id):
    assert broken_at(engagement_id) is None


@pytest.mark.parametrize("sql", ["UPDATE audit_events SET actor = 'someone'", "DELETE FROM audit_events"])
def test_database_refuses_to_change_the_log(engagement_id, sql):
    with pytest.raises(IntegrityError, match="append-only"), engine.begin() as conn:
        conn.execute(text(sql))


@pytest.mark.parametrize(
    ("sql", "where"),
    [
        ('UPDATE audit_events SET detail = \'{"n": 2, "text": "changed"}\' WHERE seq = 2', 2),
        ("UPDATE audit_events SET at = '2020-01-01 00:00:00.000000' WHERE seq = 3", 3),
        ("DELETE FROM audit_events WHERE seq = 2", 2),
        ("DELETE FROM audit_events WHERE seq = 4", 4),
        ("DELETE FROM audit_events; UPDATE engagements SET audit_count = 0, audit_seal = ''", 1),
        ("DELETE FROM audit_events WHERE seq = 4; UPDATE engagements SET audit_count = 3", 4),
    ],
    ids=["edited", "backdated", "middle_removed", "end_removed", "wiped", "end_removed_and_count_fixed"],
)
def test_edits_behind_the_apps_back_are_noticed(engagement_id, sql, where):
    # Someone with the database file but not the key: they can switch the triggers off.
    raw = sqlite3.connect("data/test.db")
    raw.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_TRIGGER, False)
    raw.executescript(sql)
    raw.close()
    assert broken_at(engagement_id) == where


def test_parallel_entries_do_not_break_the_chain(engagement_id):
    def add(n):
        with SessionLocal() as db:
            audit.record(db, engagement_id, "agent", "tool_call", {"n": n})
            db.commit()

    with ThreadPoolExecutor(10) as pool:
        list(pool.map(add, range(30)))
    assert broken_at(engagement_id) is None
    with SessionLocal() as db:
        assert db.get(Engagement, engagement_id).audit_count == 34
