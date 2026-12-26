from datetime import timedelta

import jwt

from app.config import get_settings
from tests.conftest import CSRF, EMAIL, PASSWORD


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- register ----------


def test_register_normalizes_email_and_hides_hash(client):
    r = client.post("/api/auth/register", json={"email": "  Sathwik@Example.COM ", "password": PASSWORD})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "sathwik@example.com"
    assert "password" not in str(body).lower()


def test_register_rejects_short_password(client):
    r = client.post("/api/auth/register", json={"email": EMAIL, "password": "short"})
    assert r.status_code == 422


def test_register_duplicate(client, registered):
    r = client.post("/api/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 409


# ---------- login ----------


def test_login_sets_hardened_cookie(client, registered):
    r = login(client)
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "path=/api/auth" in cookie


def test_login_ends_the_one_it_replaces(client, registered):
    # The new cookie takes the place of the old one, so signing out couldn't end the old login any more
    first, second = (login(client).json()["access_token"] for _ in range(2))
    assert [client.get("/api/auth/me", headers=bearer(token)).status_code for token in (first, second)] == [401, 200]


def test_login_same_error_for_unknown_user_and_wrong_password(client, registered):
    a = login(client, password="wrong-password-123")
    b = login(client, email="nobody@example.com")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_login_rate_limited(client, registered):
    for _ in range(get_settings().login_max_attempts):
        assert login(client, password="wrong-password-123").status_code == 401
    r = login(client)  # even the right password is blocked now
    assert r.status_code == 429
    assert "retry-after" in r.headers


# ---------- access token ----------


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_with_token(client, registered):
    token = login(client).json()["access_token"]
    r = client.get("/api/auth/me", headers=bearer(token))
    assert r.status_code == 200 and r.json()["email"] == EMAIL


def test_rejects_alg_none_token(client, registered):
    token = login(client).json()["access_token"]
    claims = jwt.decode(token, options={"verify_signature": False})
    forged = jwt.encode(claims, key=None, algorithm="none")
    assert client.get("/api/auth/me", headers=bearer(forged)).status_code == 401


def test_rejects_token_signed_with_other_key(client, registered):
    token = login(client).json()["access_token"]
    claims = jwt.decode(token, options={"verify_signature": False})
    forged = jwt.encode(claims, "attacker-key-" + "y" * 40, algorithm="HS256")
    assert client.get("/api/auth/me", headers=bearer(forged)).status_code == 401


def test_rejects_token_without_a_session(client, registered):
    s = get_settings()
    claims = jwt.decode(login(client).json()["access_token"], options={"verify_signature": False})
    del claims["sid"]
    without = jwt.encode(claims, s.jwt_secret, algorithm="HS256")
    assert client.get("/api/auth/me", headers=bearer(without)).status_code == 401


def test_a_session_of_someone_else_does_not_count(client, registered, mallory):
    s = get_settings()
    mine = jwt.decode(login(client).json()["access_token"], options={"verify_signature": False})
    theirs = jwt.decode(mallory["Authorization"].split()[1], options={"verify_signature": False})
    mixed = jwt.encode(mine | {"sid": theirs["sid"]}, s.jwt_secret, algorithm="HS256")
    assert client.get("/api/auth/me", headers=bearer(mixed)).status_code == 401


def test_rejects_expired_token(client, registered):
    s = get_settings()
    token = login(client).json()["access_token"]
    claims = jwt.decode(token, s.jwt_secret, algorithms=["HS256"], audience=s.jwt_audience)
    claims["exp"] = claims["iat"] - 10
    expired = jwt.encode(claims, s.jwt_secret, algorithm="HS256")
    assert client.get("/api/auth/me", headers=bearer(expired)).status_code == 401


# ---------- refresh ----------


def test_refresh_requires_csrf_header(client, registered):
    login(client)
    assert client.post("/api/auth/refresh").status_code == 403


def test_refresh_rotates_token(client, registered):
    login(client)
    old = client.cookies.get("sentinel_rt")
    r = client.post("/api/auth/refresh", headers=CSRF)
    assert r.status_code == 200
    new = client.cookies.get("sentinel_rt")
    assert new and new != old
    assert client.get("/api/auth/me", headers=bearer(r.json()["access_token"])).status_code == 200


def test_refresh_reuse_revokes_whole_family(client, registered):
    login(client)
    stolen = client.cookies.get("sentinel_rt")

    # Legit user refreshes; `stolen` is now rotated out.
    fresh = client.post("/api/auth/refresh", headers=CSRF)
    assert fresh.status_code == 200
    legit = client.cookies.get("sentinel_rt")

    # Attacker replays the old token -> reuse detected.
    client.cookies.clear()
    client.cookies.set("sentinel_rt", stolen, path="/api/auth")
    assert client.post("/api/auth/refresh", headers=CSRF).status_code == 401

    # The legit user's current token died with the family, and so did every access token from it.
    client.cookies.clear()
    client.cookies.set("sentinel_rt", legit, path="/api/auth")
    assert client.post("/api/auth/refresh", headers=CSRF).status_code == 401
    assert client.get("/api/auth/me", headers=bearer(fresh.json()["access_token"])).status_code == 401


def test_refresh_keeps_the_older_access_token_alive(client, registered):
    older = login(client).json()["access_token"]
    client.post("/api/auth/refresh", headers=CSRF)
    assert client.get("/api/auth/me", headers=bearer(older)).status_code == 200  # a request may be on its way with it


def test_refresh_expired(client, registered):
    from app.db import SessionLocal
    from app.models import RefreshToken, utcnow

    login(client)
    with SessionLocal() as db:
        for rt in db.query(RefreshToken).all():
            rt.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.post("/api/auth/refresh", headers=CSRF).status_code == 401


def test_refresh_token_stored_hashed(client, registered):
    from app.db import SessionLocal
    from app.models import RefreshToken

    login(client)
    raw = client.cookies.get("sentinel_rt")
    with SessionLocal() as db:
        hashes = [rt.token_hash for rt in db.query(RefreshToken).all()]
    assert raw not in hashes and all(len(h) == 64 for h in hashes)


# ---------- logout ----------


def test_logout_kills_refresh(client, registered):
    login(client)
    rt = client.cookies.get("sentinel_rt")
    assert client.post("/api/auth/logout", headers=CSRF).status_code == 204
    client.cookies.set("sentinel_rt", rt, path="/api/auth")
    assert client.post("/api/auth/refresh", headers=CSRF).status_code == 401


def test_logout_ends_the_access_token_at_once(client, registered):
    other_device = login(client).json()["access_token"]
    client.cookies.clear()
    old = login(client).json()["access_token"]
    refreshed = client.post("/api/auth/refresh", headers=CSRF).json()["access_token"]  # of the second login
    assert client.post("/api/auth/logout", headers=CSRF).status_code == 204
    for token, status in ((old, 401), (refreshed, 401), (other_device, 200)):
        assert client.get("/api/auth/me", headers=bearer(token)).status_code == status


def test_logout_all_kills_every_session(client, registered):
    from fastapi.testclient import TestClient

    from app.main import app

    other = TestClient(app, base_url="http://localhost")  # second device
    others = login(other).json()["access_token"]
    token = login(client).json()["access_token"]
    assert client.post("/api/auth/logout-all", headers=bearer(token)).status_code == 204
    assert other.post("/api/auth/refresh", headers=CSRF).status_code == 401
    assert [client.get("/api/auth/me", headers=bearer(t)).status_code for t in (token, others)] == [401, 401]


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
