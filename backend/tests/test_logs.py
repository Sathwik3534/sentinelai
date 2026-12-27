import io
import json
import logging

import pytest

from app.logs import JsonFormatter
from app.routers import auth
from tests.conftest import EMAIL, PASSWORD, newest_code


@pytest.fixture
def lines():
    """What the server writes, line by line."""
    written = io.StringIO()
    handler = logging.StreamHandler(written)
    handler.setFormatter(JsonFormatter())
    logging.getLogger().addHandler(handler)
    yield lambda: written.getvalue().splitlines()
    logging.getLogger().removeHandler(handler)


def test_request_line_has_an_id_and_no_private_data(client, registered, lines):
    r = client.post("/api/auth/login?token=in-the-url", json={"email": EMAIL, "password": PASSWORD})
    entry = next(e for e in map(json.loads, lines()) if e["message"] == "request" and e["path"] == "/api/auth/login")
    assert (entry["method"], entry["status"], entry["request_id"]) == ("POST", 200, r.headers["x-request-id"])
    everything = "\n".join(lines())
    for private in ("in-the-url", EMAIL, PASSWORD, r.json()["access_token"], client.cookies["sentinel_rt"]):
        assert private not in everything


def test_attacker_cannot_forge_log_lines_or_ids(client, lines):
    r = client.get("/api/x%0a%7B%22message%22:%22forged%22%7D", headers={"X-Request-ID": "chosen-by-attacker"})
    assert r.headers["x-request-id"] != "chosen-by-attacker"
    assert [json.loads(line)["message"] for line in lines()] == ["request"]


def test_failed_login_is_recorded_without_the_typed_email(client, registered, lines):
    client.post("/api/auth/login", json={"email": EMAIL, "password": "wrong-password"})
    client.post("/api/auth/login", json={"email": "my-password-by-mistake@example.com", "password": "x"})
    failed = [e for e in map(json.loads, lines()) if e["message"] == "login failed"]
    assert [e["user_id"] for e in failed] == [registered["id"], None]
    assert "by-mistake" not in "".join(lines())


def test_a_reset_is_recorded_without_the_code_and_the_address(client, registered, lines):
    ticket = client.post("/api/auth/forgot", json={"email": EMAIL}).json()["ticket"]
    code, new = newest_code(), "a-new-one-for-2027"
    for typed in ("2222-2222", code):
        client.post("/api/auth/reset", json={"ticket": ticket, "code": typed, "password": new})
    everything = "".join(lines())
    assert "wrong code" in everything and "password reset" in everything
    for private in (EMAIL, ticket, new, "2222-2222", "22222222", code, code.replace("-", "")):
        assert private not in everything


def test_unexpected_error_is_logged_but_not_shown(client, lines, monkeypatch):
    def broken(_):
        raise RuntimeError("internal detail")

    monkeypatch.setattr(auth, "hash_password", broken)
    r = client.post("/api/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 500 and "internal detail" not in r.text
    assert r.headers["x-frame-options"] == "DENY"
    entry = next(e for e in map(json.loads, lines()) if "exception" in e)
    assert "internal detail" in entry["exception"] and entry["request_id"] == r.json()["request_id"]
