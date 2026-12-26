"""A tiny HTTP client for the evals. Only loopback addresses are allowed: the eval never touches another host."""

import http.client
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def loopback_only(url: str) -> str:
    """Raises unless the URL points at this machine. The app and Juice Shop both live here; nothing else is in scope."""
    host = (urlsplit(url).hostname or "").lower()
    if host not in LOOPBACK:
        raise ValueError(f"{url!r} is not a loopback address; the eval only runs against a local lab")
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
        self.base = loopback_only(base).rstrip("/")
        self.timeout = timeout

    def request(self, method: str, path: str, body: str | None = None, headers: dict[str, str] | None = None) -> Resp:
        data = body.encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)  # noqa: S310 (loopback only)
        for name, value in (headers or {}).items():
            req.add_header(name, value)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 (loopback only, checked above)
                return Resp(resp.status, _read(resp), dict(resp.headers.items()))
        except urllib.error.HTTPError as e:
            return Resp(e.code, _read(e), dict(e.headers.items()))


def _read(resp: Any) -> str:
    """Reads the body. Juice Shop's /ftp listing announces more bytes than it sends; keep what did arrive."""
    try:
        raw: bytes = resp.read()
    except http.client.IncompleteRead as e:
        raw = e.partial
    return raw.decode("utf-8", "replace")
