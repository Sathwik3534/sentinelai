import json
import time

import httpx2
import pytest

from app.services import lab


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


def test_a_path_search_comes_through(runner):
    answer = {"found": [{"path": "/ftp", "status": 200, "type": "text/html"}], "tried": 28}
    assert runner(iter([json.dumps(answer).encode()])) == answer


@pytest.mark.parametrize(
    "nonsense",
    [
        b"",
        b"<html>",
        b"\xff\xfe",
        b"5",
        b"[1, 2]",
        b"null",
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


def test_an_answer_that_never_ends_is_cut_off(runner, monkeypatch):
    monkeypatch.setattr(lab, "TIMEOUT", 0.2)

    def drip():
        for _ in range(40):
            time.sleep(0.05)
            yield b"a"

    start = time.monotonic()
    assert "error" in runner(drip())
    assert time.monotonic() - start < 1
