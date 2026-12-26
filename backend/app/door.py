"""Lets you open Juice Shop in the browser, but only as 127.0.0.1. Runs in its own container.

A port can't be opened on a network without internet, so this passes the traffic on and Juice Shop itself stays cut off.

Browsers share cookies between all ports of one name. As "localhost", Juice Shop would be handed SentinelAI's login
cookie, and a hacked Juice Shop can send your browser there by itself. So only visitors who use the other name get in.
"""

import asyncio
import contextlib

SHOP = ("juice-shop", 3000)
WRONG_NAME = (
    b"HTTP/1.1 421 Misdirected Request\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n"
    b"Open Juice Shop as 127.0.0.1. Under any other name it could get the login cookie of SentinelAI.\n"
)


def _uses_the_right_name(request: bytes) -> bool:
    headers = [line.partition(b":") for line in request.split(b"\r\n")[1:]]
    names = [value.strip().split(b":")[0] for name, _, value in headers if name.lower() == b"host"]
    return names == [b"127.0.0.1"]


async def _pass_on(source: asyncio.StreamReader, sink: asyncio.StreamWriter) -> None:
    while data := await source.read(65_536):
        sink.write(data)
        await sink.drain()


async def visit(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    hung_up = (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError)
    with contextlib.closing(writer), contextlib.suppress(*hung_up):
        # The first request is enough: a browser never uses one connection for two names
        request = await reader.readuntil(b"\r\n\r\n")
        if not _uses_the_right_name(request):
            writer.write(WRONG_NAME)
            return
        from_shop, to_shop = await asyncio.open_connection(*SHOP)
        with contextlib.closing(to_shop):
            to_shop.write(request)
            both_ways = [asyncio.create_task(_pass_on(*way)) for way in ((reader, to_shop), (from_shop, writer))]
            done, still_open = await asyncio.wait(both_ways, return_when=asyncio.FIRST_COMPLETED)
            for task in still_open:
                task.cancel()
            await asyncio.gather(*done)


async def main() -> None:
    server = await asyncio.start_server(visit, "0.0.0.0", 3000)  # noqa: S104 (in a container, on loopback outside)
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
