import pytest


def test_only_our_own_address_is_answered(client):
    # Any website can point its own name at this machine (DNS rebinding). Its pages could then use the app like ours.
    for host, status in {
        "evil.example:8000": 400,
        "127.0.0.1:8000": 400,
        "localhost:8000": 200,
        "backend:8000": 200,
    }.items():
        assert client.get("/api/health", headers={"Host": host}).status_code == status, host


def test_refused_input_is_not_repeated(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "password": "too-short"})
    assert r.status_code == 422
    assert r.json()["detail"][0]["msg"] == "String should have at least 12 characters"
    assert "too-short" not in r.text


@pytest.mark.parametrize("path", ["/api/auth/login", "/api/auth/register", "/api/auth/forgot"])
def test_text_that_is_not_real_text_is_refused(client, path):
    half_a_character = '{"email": "\\ud800@example.com", "password": "\\ud800"}'
    r = client.post(path, content=half_a_character, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
