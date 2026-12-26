import json
import socket
import threading
import time
from types import SimpleNamespace

import httpx2
import pytest

from app.services import RunFailed, lab


@pytest.fixture
def runner(monkeypatch):
    """A stand-in for the runner. Some of these behave as if a hostile page had taken it over."""

    def answers(parts):
        transport = httpx2.MockTransport(lambda _: httpx2.Response(200, content=parts))
        monkeypatch.setattr(httpx2, "HTTPTransport", lambda uds: transport)
        return lab.call("/request", {})

    return answers


def test_a_normal_answer_comes_through(runner):
    assert runner(iter([b'{"status": 200, ', b'"body": "hi"}'])) == {"status": 200, "body": "hi"}


@pytest.fixture
def target(monkeypatch):
    """A target with a few pages. Like many apps, it answers every other path with its start page."""
    target = SimpleNamespace(pages={}, asked=[])

    def answer(_, job):
        target.asked.append(job["url"])
        return target.pages.get(job["url"], {"status": 200, "headers": {}, "body": "start page"})

    monkeypatch.setattr(lab, "call", answer)
    monkeypatch.setattr(lab.time, "sleep", lambda _: None)
    return target


def search():
    return lab.find_paths("juice-shop:3000", lab.paths_to_try(), lambda: None)


def test_a_path_search_finds_what_is_there(target):
    target.pages = {
        "/ftp": {"status": 200, "headers": {"Content-Type": "text/html"}, "body": "files"},
        "/admin": {"status": 404, "headers": {}, "body": "not here"},
        "/backup": {"error": "The request failed: timed out"},  # one hanging page doesn't spoil the search
        "/uploads": {"status": 403},  # a hacked runner may leave out the rest
    }
    found = [{"path": "/ftp", "status": 200, "type": "text/html"}, {"path": "/uploads", "status": 403, "type": ""}]
    assert search() == {"found": found, "tried": 1 + len(lab.COMMON_PATHS)}
    assert target.asked[1:] == lab.COMMON_PATHS


def test_a_path_search_stays_short(target):
    # Each answer may be 100,000 bytes. All 30 together would be far too much for the model, and it is billed for them.
    huge = {"status": 200, "headers": {"Content-Type": "x" * 90_000}, "body": "files"}
    target.pages = dict.fromkeys(lab.COMMON_PATHS, huge)
    assert len(json.dumps(search())) < 6000


def test_a_path_search_ends_when_its_time_is_up(target, monkeypatch):
    monkeypatch.setattr(lab, "SEARCH_TIME", -1)
    assert search() == {"found": [], "tried": 1}


def test_a_path_search_gives_up_when_the_target_is_not_there(monkeypatch):
    monkeypatch.setattr(lab, "call", lambda *_: {"error": "The request failed: refused"})
    assert search() == {"error": "The request failed: refused"}


@pytest.mark.parametrize(
    "nonsense",
    [
        b"",
        b"<html>",
        b"\xff\xfe",
        b"5",
        b"[1, 2]",
        b"null",
        b"{}",
        b'{"found": 5}',
        b'{"status": {"a": 1}}',
        b'{"status": "\\ud800"}',
        b'{"body": "\\ud800"}',
        b'{"status": ' + b"9" * 5000 + b"}",
        b'{"status": ' + b"[" * 500 + b"]" * 500 + b"}",
        b'{"status": ' + b"[" * 20_000 + b"]" * 20_000 + b"}",
        b'{"error": "' + b"x" * 50_000 + b'"}',
    ],
    ids=lambda answer: str(answer[:20]),
)
def test_nonsense_is_an_error_and_not_a_crash(runner, nonsense):
    # Some of these would end the run. Others would get into the log, and then nobody could open it any more.
    assert runner(iter([nonsense])) == {"error": "The runner's answer made no sense"}


def test_a_flood_is_cut_off(runner):
    # All of it would end up in our memory and go to the model, which costs money
    sent = []

    def flood():
        for _ in range(1000):
            sent.append(1)
            yield b"a" * 10_000

    assert "error" in runner(flood())
    assert len(sent) < 20


@pytest.mark.parametrize(
    ("first", "again"),
    [
        (b"", b"HTTP/1.1 103 Early Hints\r\n\r\n"),
        (b"HTTP/1.1 200 OK\r\nX: ", b"a"),
        (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n", b"1\r\na\r\n"),
    ],
    ids=["hints", "headers", "body"],
)
def test_an_answer_that_never_ends_is_cut_off(monkeypatch, first, again):
    """A real connection, over TCP and not the socket file, because Windows has none."""
    server, tcp = socket.create_server(("127.0.0.1", 0)), httpx2.HTTPTransport
    connect = socket.create_connection
    monkeypatch.setattr(httpx2, "HTTPTransport", lambda uds: tcp())
    monkeypatch.setattr(socket, "create_connection", lambda _, *a, **k: connect(server.getsockname(), *a, **k))
    monkeypatch.setattr(lab, "TIMEOUT", 0.3)

    def drip():
        line, _ = server.accept()
        with line:
            line.recv(65536)
            line.sendall(first)
            for _ in range(60):
                time.sleep(0.05)
                line.sendall(again)

    def never_mind_that_we_hung_up():
        try:
            drip()
        except OSError:
            pass

    threading.Thread(target=never_mind_that_we_hung_up, daemon=True).start()
    start = time.monotonic()
    with server, pytest.raises(RunFailed):
        lab.call("/request", {})
    assert time.monotonic() - start < 1
