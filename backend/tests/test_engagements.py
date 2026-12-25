import pytest

from app.main import app
from tests.conftest import sign_in

TARGET = "juice-shop:3000"
# Everything else must refuse a request without a login. New endpoints are covered automatically.
PUBLIC = {"/api/health", "/api/auth/register", "/api/auth/login", "/api/auth/refresh", "/api/auth/logout"}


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


def test_every_endpoint_needs_a_login(client):
    protected = [(path, method) for path, ops in app.openapi()["paths"].items() for method in ops if path not in PUBLIC]
    assert len(protected) > 5
    for path, method in protected:
        assert client.request(method, path).status_code == 401, (method, path)


def test_owner_can_create_list_and_close(client, alice, engagement):
    assert client.get("/api/engagements", headers=alice).json() == [engagement]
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
