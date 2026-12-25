"""Hands requests to the runner, the only container that can reach the lab."""

import json
import time
from typing import Any

import httpx2

from app.config import get_settings
from app.services import RunFailed

TIMEOUT = 60  # seconds
# The runner cuts pages off itself. This is for the day a hostile page takes over the runner: everything it sends would
# fill up our memory and go to the model, which costs money.
MAX_ANSWER = 100_000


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
    answer: dict[str, Any] = json.loads(text)
    return answer
