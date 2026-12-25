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
