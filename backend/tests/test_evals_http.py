"""The eval sends a password and a token around. They must stay on this computer, whatever Juice Shop answers."""

import http.server
import threading
import urllib.request

import pytest

from evals._http import Http, loopback_only


class Handler(http.server.BaseHTTPRequestHandler):
    """Writes down what it was asked, and answers with a redirect if the test wants one."""

    protocol_version = "HTTP/1.1"  # keeps connections open, like Juice Shop

    def do_GET(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.seen.append(f"{self.command} {self.path}")
        self.send_response(self.server.status)
        if self.server.status != 200:
            self.send_header("Location", self.server.location)
        self.send_header("Content-Length", "14" if self.path == "/ftp" else "2")
        self.end_headers()
        self.wfile.write(b"{}")

    do_POST = do_GET

    def log_message(self, *_):
        pass


@pytest.fixture
def lab_and_stranger():
    """Two local servers: the lab, and one that stands for a computer the eval must never contact."""
    servers = [http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) for _ in range(2)]
    for server in servers:
        server.seen, server.status, server.url = [], 200, f"http://127.0.0.1:{server.server_port}"
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield servers
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_an_answer_and_never_followed(lab_and_stranger, status):
    lab, stranger = lab_and_stranger
    lab.status, lab.location = status, stranger.url + "/anything"
    resp = Http(lab.url).request("GET", "/api/Challenges/")
    assert (lab.seen, stranger.seen) == (["GET /api/Challenges/"], [])
    assert (resp.status, resp.headers["Location"], resp.json()) == (status, lab.location, {})


def test_no_proxy_is_ever_used(lab_and_stranger, monkeypatch):
    lab, stranger = lab_and_stranger
    monkeypatch.setenv("HTTP_PROXY", stranger.url)
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.setattr(urllib.request, "_opener", None)  # urlopen would remember the proxies of its first call
    Http(lab.url).request("POST", "/api/auth/login", '{"password": "x"}', {"Authorization": "Bearer x"})
    assert (lab.seen, stranger.seen) == (["POST /api/auth/login"], [])


def test_a_page_shorter_than_promised_costs_no_time(lab_and_stranger):
    # Juice Shop does this on /ftp: it announces 12 bytes more than it sends
    lab, _ = lab_and_stranger
    assert Http(lab.url, timeout=1).request("GET", "/ftp").text == "{}"


@pytest.mark.parametrize(
    "url", ["http://example.com", "http://localhost.example.com", "http://localhost@example.com", "https://localhost"]
)
def test_only_plain_http_to_this_computer(url):
    # The client can't speak https. Sending the password without it, and not saying so, would be worse than refusing.
    with pytest.raises(ValueError):
        loopback_only(url)
