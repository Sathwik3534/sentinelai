"""A tiny HTTP client for the evals. Only loopback addresses are allowed: the eval never touches another host."""

import http.client
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def loopback_only(url: str) -> str:
    """Raises unless the URL points at this machine. The app and Juice Shop both live here; nothing else is in scope."""
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname not in LOOPBACK:
        raise ValueError(f"{url!r} is not an http:// loopback address; the eval only runs against a local lab")
    return url


@dataclass
class Resp:
    status: int
    text: str
    headers: dict[str, str]

    def json(self) -> Any:
        return json.loads(self.text)


class Http:
    """Blocking HTTP with a short timeout. Sends the path exactly as given, so %2500 and the like reach the target."""

    def __init__(self, base: str, timeout: float = 30) -> None:
        parts = urlsplit(loopback_only(base))
        self.host, self.port = parts.hostname or "", parts.port
        self.timeout = timeout

    def request(self, method: str, path: str, body: str | None = None, headers: dict[str, str] | None = None) -> Resp:
        # Not urllib: it follows redirects and uses the system's proxy. Either one would take us to another host.
        connection = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            data = body.encode() if body is not None else None
            # "close", because Juice Shop announces more than it sends on /ftp. Otherwise we'd wait for the rest.
            connection.request(method, path, data, {"Connection": "close", **(headers or {})})
            resp = connection.getresponse()
            return Resp(resp.status, _read(resp), dict(resp.headers.items()))
        finally:
            connection.close()


def _read(resp: Any) -> str:
    """Reads the body. Juice Shop's /ftp listing announces more bytes than it sends; keep what did arrive."""
    try:
        raw: bytes = resp.read()
    except http.client.IncompleteRead as e:
        raw = e.partial
    return raw.decode("utf-8", "replace")
