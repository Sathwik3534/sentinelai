"""Hands requests to the runner, the only container that can reach the lab."""

from typing import Any

import httpx2

from app.config import get_settings
from app.services import RunFailed


def call(path: str, job: dict[str, Any]) -> dict[str, Any]:
    transport = httpx2.HTTPTransport(uds=get_settings().runner_socket)
    try:
        with httpx2.Client(transport=transport, base_url="http://runner", timeout=60) as http:
            answer: dict[str, Any] = http.post(path, json=job).raise_for_status().json()
            return answer
    except httpx2.HTTPError as e:
        raise RunFailed("The lab runner didn't answer. Start everything with: docker compose up -d") from e
