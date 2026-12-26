"""The door in front of Juice Shop, with real connections. A small server plays Juice Shop."""

import asyncio
import contextlib

import pytest

from app import door


def knock(monkeypatch, *says):
    """Opens a connection to the door and says these things. Returns what came back and what arrived at Juice Shop."""
    arrived = []

    async def shop(reader, writer):
        while said := await reader.read(1000):
            arrived.append(said)
            writer.write(b"Juice Shop heard " + said)
        writer.close()

    async def visit():
        async with (
            await asyncio.start_server(shop, "127.0.0.1", 0) as behind,
            await asyncio.start_server(door.visit, "127.0.0.1", 0) as front,
        ):
            monkeypatch.setattr(door, "SHOP", behind.sockets[0].getsockname())
            reader, writer = await asyncio.open_connection(*front.sockets[0].getsockname())
            heard = b""
            with contextlib.closing(writer), contextlib.suppress(ConnectionResetError):
                for said in says:
                    writer.write(said)
                    heard += await asyncio.wait_for(reader.read(1000), 5)
            return heard

    return asyncio.run(visit()), b"".join(arrived)


@pytest.mark.parametrize("host", [b"Host: 127.0.0.1:3001", b"hOST:127.0.0.1"])
def test_visitors_who_use_the_right_name_get_through(monkeypatch, host):
    request = b"GET / HTTP/1.1\r\nAccept: */*\r\n" + host + b"\r\n\r\n"
    heard, arrived = knock(monkeypatch, request, b"more")  # "more" is how a live connection goes on
    assert arrived == request + b"more"
    assert heard == b"Juice Shop heard " + request + b"Juice Shop heard more"


@pytest.mark.parametrize(
    "hosts",
    [
        [b"localhost:3001"],
        [b"LOCALHOST"],
        [b"[::1]:3001"],
        [b"127.0.0.1.example.com"],
        [b""],
        [],
        [b"127.0.0.1:3001", b"localhost:3001"],
        [b"localhost:3001", b"127.0.0.1:3001"],
    ],
    ids=str,
)
def test_nobody_gets_in_under_another_name(monkeypatch, hosts):
    # A browser sends SentinelAI's login cookie to every port of localhost. Juice Shop must never see it.
    lines = [b"GET /api/auth/x HTTP/1.1", *(b"Host: " + host for host in hosts), b"Cookie: sentinel_rt=secret"]
    heard, arrived = knock(monkeypatch, b"\r\n".join(lines) + b"\r\n\r\n")
    assert arrived == b""
    assert heard.startswith(b"HTTP/1.1 421 ")
    assert b"127.0.0.1" in heard


def test_visitors_who_never_finish_their_request_get_nowhere(monkeypatch):
    heard, arrived = knock(monkeypatch, b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nX: " + b"a" * 200_000)
    assert (heard, arrived) == (b"", b"")
