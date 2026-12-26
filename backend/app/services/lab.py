"""Hands requests to the runner, the only container that can reach the lab."""

import time
from typing import Any

import httpx2
from pydantic import BaseModel, Field, ValidationError

from app.config import get_settings
from app.services import RunFailed

TIMEOUT = 60  # seconds
# The runner cuts pages off itself. This is for the day a hostile page takes over the runner: everything it sends would
# fill up our memory and go to the model, which costs money.
MAX_ANSWER = 100_000


class Answer(BaseModel):
    """All the runner may say. Anything else would end the run, or get into the log and make it unreadable."""

    status: int = Field(default=0, le=999)
    headers: dict[str, str] = {}
    body: str = ""
    truncated: bool = False
    found: list[dict[str, str | int]] = []
    tried: int = 0
    blocked: str = Field(default="", max_length=1000)
    error: str = Field(default="", max_length=1000)


def call(path: str, job: dict[str, Any]) -> dict[str, Any]:
    transport = httpx2.HTTPTransport(uds=get_settings().runner_socket)
    deadline = time.monotonic() + TIMEOUT
    text = b""
    try:
        with (
            httpx2.Client(transport=transport, base_url="http://runner", timeout=TIMEOUT) as http,
            http.stream("POST", path, json=job) as response,
        ):
            response.raise_for_status()
            for part in response.iter_raw():
                text += part
                if len(text) > MAX_ANSWER or time.monotonic() > deadline:
                    return {"error": "The answer was too big or took too long"}
    except httpx2.HTTPError as e:
        raise RunFailed("The lab runner didn't answer. Start everything with: docker compose up -d") from e
    try:
        return Answer.model_validate_json(text).model_dump(exclude_unset=True)
    except ValidationError:
        return {"error": "The runner's answer made no sense"}
