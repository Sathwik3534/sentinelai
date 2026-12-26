import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal, engine
from app.models import AuditEvent, Engagement, Finding, Run, User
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


def test_every_part_of_an_entry_is_signed():
    entry = {"engagement_id": "a", "seq": 1, "at": datetime(2026, 1, 1, tzinfo=UTC), "actor": "b", "action": "c"}
    other = {"engagement_id": "x", "seq": 2, "at": datetime(2026, 1, 2, tzinfo=UTC), "actor": "x", "action": "x"}
    entry, other = entry | {"detail": {"d": 1}}, other | {"detail": {"d": 2}}
    assert {column.name for column in AuditEvent.__table__.columns} == entry.keys() | {"id", "signature"}
    changed = [entry | {name: value} for name, value in other.items()]
    signatures = [audit._signature(AuditEvent(**values), "before") for values in (entry, *changed)]
    signatures.append(audit._signature(AuditEvent(**entry), "another one before"))
    assert len(set(signatures)) == len(signatures)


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
        ("UPDATE audit_events SET signature = 'é' WHERE seq = 2", 2),
        ("UPDATE engagements SET audit_seal = x'00ff'", 5),
        ("UPDATE engagements SET audit_count = 99", 5),
    ],
    ids=["edited", "backdated", "middle_removed", "end_removed", "wiped", "count_fixed", "accent", "bytes", "count"],
)
def test_edits_behind_the_apps_back_are_noticed(engagement_id, sql, where):
    # Someone with the database file but not the key: they can switch the triggers off.
    raw = sqlite3.connect("data/test.db")
    raw.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_TRIGGER, False)
    raw.executescript(sql)
    raw.close()
    assert broken_at(engagement_id) == where


def find(engagement_id, **logged):
    """Saves a finding the way the agent does, but logs only these parts of it."""
    with SessionLocal() as db:
        run = Run(engagement_id=engagement_id, demo=True, messages=[], status="stopped")
        db.add(run)
        db.flush()
        text = {"title": "Open folder", "severity": "low", "endpoint": "GET /ftp", "evidence": "e", "steps": "s"}
        db.add(Finding(engagement_id=engagement_id, run_id=run.id, fix="f", **text | logged))
        audit.record(db, engagement_id, "agent", "finding", logged)
        db.commit()


def test_entries_from_before_we_logged_whole_findings_still_match(engagement_id):
    find(engagement_id, title="Open folder", severity="low", endpoint="GET /ftp")
    assert broken_at(engagement_id) is None


def test_the_cost_of_a_run_is_only_logged_to_a_hundredth_of_a_cent(engagement_id):
    with SessionLocal() as db:
        db.add(Run(engagement_id=engagement_id, demo=False, messages=[], status="done", steps=3, cost=0.0749412))
        audit.record(db, engagement_id, "agent", "run done", {"steps": 3, "cost": 0.0749})
        db.commit()
    assert broken_at(engagement_id) is None


def test_a_finding_saved_while_we_read_is_no_false_alarm(engagement_id):
    with SessionLocal() as db:
        engagement = db.get(Engagement, engagement_id)  # as it is before the finding
        find(engagement_id, title="Open folder")
        assert audit.first_broken_entry(db, engagement) is None


def test_a_clock_that_was_set_back_is_no_false_alarm(engagement_id):
    find(engagement_id, title="First")
    find(engagement_id, title="Second")
    with engine.begin() as conn:
        conn.execute(text("UPDATE findings SET created_at = '2020-01-01 00:00:00.000000' WHERE title = 'Second'"))
    assert broken_at(engagement_id) is None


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
