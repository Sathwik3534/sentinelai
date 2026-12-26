"""Hands requests to the runner, the only container that can reach the lab."""

import contextlib
import secrets
import threading
import time
from collections.abc import Callable
from typing import Any

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.config import get_settings
from app.services import RunFailed

TIMEOUT = 60  # seconds
SEARCH_TIME = 40  # seconds for all common paths together
COMMON_PATHS = """
/.env /.git/HEAD /.well-known/security.txt /admin /api /api-docs /api/Products /api/Users /assets /backup /config
/console /debug /encryptionkeys /ftp /graphql /health /login /logs /metrics /redirect /robots.txt /server-status
/rest/admin/application-configuration /rest/admin/application-version /rest/products/search /snippets /support/logs
/swagger.json /uploads
""".split()
# The runner cuts pages off itself. This is for the day a hostile page takes over the runner: everything it sends would
# fill up our memory and go to the model, which costs money.
MAX_ANSWER = 100_000


class Answer(BaseModel):
    """All the runner may say. Anything else would end the run, or get into the log and make it unreadable."""

    model_config = ConfigDict(extra="forbid")

    status: int = Field(default=0, le=999)
    headers: dict[str, str] = {}
    body: str = ""
    truncated: bool = False
    blocked: str = Field(default="", max_length=1000)
    error: str = Field(default="", max_length=1000)


def call(path: str, job: dict[str, Any]) -> dict[str, Any]:
    transport = httpx2.HTTPTransport(uds=get_settings().runner_socket)
    http = httpx2.Client(transport=transport, base_url="http://runner", timeout=TIMEOUT)
    alarm = threading.Timer(TIMEOUT, http.close)  # the timeout above starts again with every byte, this one doesn't
    alarm.start()
    text = b""
    try:
        with http, http.stream("POST", path, json=job) as response:
            response.raise_for_status()
            for part in response.iter_raw():
                text += part
                if len(text) > MAX_ANSWER:
                    return {"error": "The answer was too big"}
    except httpx2.HTTPError as e:
        raise RunFailed("The lab runner didn't answer. Start everything with: docker compose up -d") from e
    finally:
        alarm.cancel()
    answer: dict[str, Any] = {}
    with contextlib.suppress(ValidationError):
        answer = Answer.model_validate_json(text).model_dump(exclude_unset=True)
    return answer if {"status", "blocked", "error"} & answer.keys() else {"error": "The runner's answer made no sense"}


def paths_to_try() -> list[str]:
    """The first one is made up. Many apps answer every unknown path with the same page, and this shows which one."""
    return [f"/{secrets.token_hex(8)}", *COMMON_PATHS]


def find_paths(target: str, paths: list[str], before_each: Callable[[], None]) -> dict[str, Any]:
    """Tries them one at a time, so that a run can be stopped between two of them: then `before_each` raises."""

    def get(path: str) -> dict[str, Any]:
        time.sleep(0.05)  # be gentle: this must not turn into a flood
        before_each()
        return call("/request", {"target": target, "method": "GET", "url": path})

    unknown = get(paths[0])
    if "status" not in unknown:
        return unknown
    found, tried = [], 1
    deadline = time.monotonic() + SEARCH_TIME
    for path in paths[1:]:
        if time.monotonic() > deadline:
            break
        tried += 1
        page = get(path)
        status, body = page.get("status", 404), page.get("body")
        if status != 404 and (status, body) != (unknown["status"], unknown.get("body")):
            kind = page.get("headers", {}).get("Content-Type", "")[:100]
            found.append({"path": path, "status": status, "type": kind})
    return {"found": found, "tried": tried}
