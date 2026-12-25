import http.server
import ipaddress
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import runner

LAB_NETWORKS = runner.LAB_NETWORKS
seen = []


class Lab(http.server.BaseHTTPRequestHandler):
    """A tiny stand-in for the app under test."""

    protocol_version = "HTTP/1.1"  # keeps connections open, like most servers
    hangs_on = ""

    def do_GET(self):
        if self.path == self.hangs_on:
            threading.Event().wait(2)
        if self.path == "/drip":
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\nConnection: close\r\n\r\n")
            for _ in range(30):
                threading.Event().wait(0.1)
                self.wfile.write(b"x")
        if self.path == "/garbage":
            return self.wfile.write(b"y" * 50_000 + b"\r\n\r\n")
        length = int(self.headers.get("Content-Length", 0))
        seen.append((self.command, self.path, self.headers["Host"], self.rfile.read(length)))
        status, headers, body = {
            "/moved": (302, {"Location": "http://example.com/"}, b""),
            "/big": (200, {f"X-{'n' * 5000}-{i}": "v" * 50_000 for i in range(80)}, b"x" * 1_000_000),
            "/ftp": (200, {"Content-Type": "text/html"}, b"files"),
        }.get(self.path, (200, {}, b"the same page for every unknown path"))
        self.send_response(status)
        promised = 100 if self.path == "/short" else len(body)
        for name, value in {**headers, "Content-Length": str(promised)}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET

    def log_message(self, *_):
        pass


@pytest.fixture
def lab(monkeypatch):
    """The runner, with one lab target: a local server under the name "lab"."""
    seen.clear()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Lab)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    target = f"lab:{server.server_port}"
    monkeypatch.setenv("SENTINEL_LAB_TARGETS", f'["{target}"]')
    monkeypatch.setattr(runner, "LAB_NETWORKS", [ipaddress.ip_network("127.0.0.0/8")])
    monkeypatch.setattr(runner.socket, "gethostbyname", lambda _: "127.0.0.1")
    monkeypatch.setattr(runner.time, "sleep", lambda _: None)
    api = TestClient(runner.app)

    def send(url, target=target, method="GET", **job):
        return api.post("/request", json={"target": target, "method": method, "url": url, **job}).json()

    send.target, send.api = target, api
    yield send
    server.shutdown()
    server.server_close()


def test_sends_the_request_and_returns_the_answer(lab):
    r = lab("/login", method="POST", body='{"a": 1}', content_type="application/json")
    assert (r["status"], r["body"]) == (200, "the same page for every unknown path")
    assert seen == [("POST", "/login", lab.target, b'{"a": 1}')]


def test_refuses_targets_and_urls_outside_the_lab(lab):
    assert "blocked" in lab("/", target="example.com:80")
    assert "blocked" in lab("http://example.com/")
    assert seen == []


@pytest.mark.parametrize("address", ["93.184.216.34", "169.254.169.254", "127.0.0.1", "0.0.0.0"])  # noqa: S104
def test_refuses_a_lab_name_that_points_elsewhere(lab, monkeypatch, address):
    monkeypatch.setattr(runner, "LAB_NETWORKS", LAB_NETWORKS)
    monkeypatch.setattr(runner.socket, "gethostbyname", lambda _: address)
    assert "outside the lab" in lab("/")["blocked"]
    assert seen == []


def test_connects_to_the_address_it_checked(lab, monkeypatch):
    # DNS rebinding: the first lookup gives a good address, every later one a bad address.
    answers = iter(["127.0.0.1"])
    monkeypatch.setattr(runner.socket, "gethostbyname", lambda _: next(answers, "93.184.216.34"))
    connected_to = []
    real = runner.http.client.HTTPConnection
    monkeypatch.setattr(
        runner.http.client, "HTTPConnection", lambda host, *a, **k: connected_to.append(host) or real(host, *a, **k)
    )
    assert lab("/")["status"] == 200
    assert connected_to == ["127.0.0.1"]


def test_redirects_are_reported_but_not_followed(lab):
    r = lab("/moved")
    assert (r["status"], r["headers"]["Location"]) == (302, "http://example.com/")
    assert len(seen) == 1


def test_huge_answers_are_cut_off(lab):
    # All of it goes to the model, and every word costs money
    r = lab("/big")
    assert len(r["body"]) == runner.MAX_BODY and r["truncated"]
    assert 1000 < len(str(r["headers"])) < 60_000


def test_garbage_does_not_end_up_in_the_log(lab):
    assert len(lab("/garbage")["error"]) < 500


def test_a_page_shorter_than_promised_costs_no_time(lab, monkeypatch):
    # Juice Shop does this on /ftp: it announces 12 bytes more than it sends
    monkeypatch.setattr(runner, "TIMEOUT", 1)
    assert lab("/short")["status"] == 200


def test_a_target_cannot_keep_us_busy_byte_by_byte(lab, monkeypatch):
    monkeypatch.setattr(runner, "TIMEOUT", 0.5)
    start = time.monotonic()
    r = lab("/drip")
    assert time.monotonic() - start < 1.5
    assert "error" in r


def test_one_hanging_page_does_not_spoil_the_search(lab, monkeypatch):
    monkeypatch.setattr(runner, "TIMEOUT", 0.5)
    monkeypatch.setattr(Lab, "hangs_on", "/backup")
    r = lab.api.post("/paths", json={"target": lab.target}).json()
    assert [f["path"] for f in r["found"]] == ["/ftp"]


def test_the_search_stops_when_its_time_is_up(lab, monkeypatch):
    monkeypatch.setattr(runner, "SEARCH_TIME", -1)
    assert lab.api.post("/paths", json={"target": lab.target}).json() == {"found": [], "tried": 0}


def test_find_paths_ignores_pages_that_exist_for_every_path(lab):
    r = lab.api.post("/paths", json={"target": lab.target}).json()
    assert [f["path"] for f in r["found"]] == ["/ftp"]


def test_unreachable_target_is_an_error_not_a_crash(lab, monkeypatch):
    monkeypatch.setenv("SENTINEL_LAB_TARGETS", '["lab:9"]')
    assert "error" in lab("/", target="lab:9")


@pytest.mark.parametrize("field", ["token", "content_type"])
def test_a_header_value_cannot_start_a_new_header(lab, field):
    job = {"target": lab.target, "method": "POST", "url": "/", "body": "x", field: "x\r\nX-Injected: yes"}
    assert lab.api.post("/request", json=job).status_code == 422
    assert seen == []
