import pytest
from pydantic import SecretStr
from sqlalchemy import event

from app.config import get_settings
from app.db import SessionLocal, engine
from app.main import app
from app.models import Finding, Run
from tests.conftest import TARGET

# Everything else must refuse a request without a login. New endpoints are covered automatically.
PUBLIC = {"/api/health"} | {
    f"/api/auth/{path}" for path in ("register", "confirm", "forgot", "reset", "login", "refresh", "logout")
}


def test_a_name_needs_more_than_spaces(client, alice):
    def create(name):
        return client.post("/api/engagements", json={"name": name, "target": "juice-shop:3000"}, headers=alice)

    assert create("   ").status_code == 422
    assert create("  Login form ").json()["name"] == "Login form"


def test_every_endpoint_needs_a_login(client):
    protected = [(path, method) for path, ops in app.openapi()["paths"].items() for method in ops if path not in PUBLIC]
    assert len(protected) > 5
    for path, method in protected:
        assert client.request(method, path).status_code == 401, (method, path)


def test_owner_can_create_list_and_close(client, alice, engagement):
    assert client.get("/api/engagements", headers=alice).json() == [{**engagement, "status": None, "findings": {}}]
    assert client.get(f"/api/engagements/{engagement['id']}", headers=alice).json() == engagement
    closed = client.post(f"/api/engagements/{engagement['id']}/close", headers=alice).json()
    assert engagement["closed_at"] is None and closed["closed_at"].endswith("Z")
    closed_again = client.post(f"/api/engagements/{engagement['id']}/close", headers=alice).json()
    assert closed_again == closed


@pytest.mark.parametrize(
    "target", ["example.com:80", "juice-shop:22", "juice-shop", "127.0.0.1:3000", "backend:8000", ""]
)
def test_only_lab_targets_are_accepted(client, alice, target):
    assert client.post("/api/engagements", json={"name": "x", "target": target}, headers=alice).status_code == 422


def test_strangers_cannot_tell_an_engagement_exists(client, mallory, engagement):
    assert client.get("/api/engagements", headers=mallory).json() == []
    for method, path in (("GET", ""), ("GET", "/audit"), ("POST", "/close")):
        real = client.request(method, f"/api/engagements/{engagement['id']}{path}", headers=mallory)
        made_up = client.request(method, f"/api/engagements/no-such-id{path}", headers=mallory)
        assert (real.status_code, real.text) == (made_up.status_code, made_up.text)
        assert real.status_code == 404


@pytest.fixture
def add(client):
    def add(headers, name, runs=(), findings=()):
        """An engagement whose runs are in these states, oldest first, and with findings as bad as these."""
        body = {"name": name, "target": TARGET}
        of = {"engagement_id": client.post("/api/engagements", json=body, headers=headers).json()["id"]}
        text = dict.fromkeys(("title", "endpoint", "evidence", "steps", "fix"), "x")
        with SessionLocal() as db:
            for status in runs:
                run = Run(**of, demo=True, messages=[], status=status)
                db.add(run)
                db.flush()
            db.add_all(Finding(**of, run_id=run.id, severity=severity, **text) for severity in findings)
            db.commit()

    return add


def test_the_list_says_how_each_engagement_is_doing(client, alice, mallory, add):
    add(alice, "new")
    add(alice, "busy", runs=["done", "failed", "running"], findings=["medium", "critical", "medium"])
    add(mallory, "not yours", runs=["waiting"], findings=["high"])
    listed = client.get("/api/engagements", headers=alice).json()
    assert {e["name"]: (e["status"], e["findings"]) for e in listed} == {
        "new": (None, {}),
        "busy": ("running", {"critical": 1, "medium": 2}),
    }


def test_what_waits_for_a_person_never_falls_off_the_list(client, alice, add):
    add(alice, "asks", runs=["waiting"])
    add(alice, "works", runs=["running"])
    for i in range(100):  # as many as the list has room for
        add(alice, f"newer {i}", runs=["done"])
    names = [e["name"] for e in client.get("/api/engagements", headers=alice).json()]
    assert names[:3] == ["asks", "works", "newer 99"]


def test_a_longer_list_takes_no_more_queries(client, alice, add):
    queries = []

    def note(_connection, _cursor, query, *_):
        queries.append(query)

    def needed():
        queries.clear()
        assert client.get("/api/engagements", headers=alice).status_code == 200
        return len(queries)

    add(alice, "one", runs=["done"], findings=["low"])
    event.listen(engine, "before_cursor_execute", note)
    try:
        for_one = needed()
        for i in range(5):
            add(alice, str(i), runs=["done"], findings=["low"])
        assert needed() == for_one
    finally:
        event.remove(engine, "before_cursor_execute", note)


def test_people_know_what_a_run_can_cost_before_they_start_one(client, alice, monkeypatch):
    free = client.get("/api/limits", headers=alice).json()
    assert free == {"demo": True, "max_steps": 30, "max_usd": 1.0}
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("sk-test"))
    assert client.get("/api/limits", headers=alice).json()["demo"] is False
