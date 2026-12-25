"""Sends the agent's requests. Runs in its own container that can reach the lab and nothing else, and holds no secrets.

It has its own list of lab targets and checks every request again, so a bug in the backend isn't enough to get out.
"""

import http.client
import ipaddress
import secrets
import socket
import threading
import time
from typing import Any, Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.config import LabSettings
from app.services.scope import ContentType, OutOfScope, Token, path_in_scope

# Docker networks live in these ranges. Leaves out the internet, this machine itself and cloud metadata (169.254.x.x).
LAB_NETWORKS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
MAX_BODY = 20_000
TIMEOUT = 10  # seconds for one request
SEARCH_TIME = 40  # seconds for all common paths together. The backend waits 60.

COMMON_PATHS = """
/.env /.git/HEAD /.well-known/security.txt /admin /api /api-docs /api/Products /api/Users /assets /backup /config
/console /debug /encryptionkeys /ftp /graphql /health /login /logs /metrics /redirect /robots.txt /server-status
/rest/admin/application-configuration /rest/admin/application-version /rest/products/search /snippets /support/logs
/swagger.json /uploads
""".split()

app = FastAPI(docs_url=None, openapi_url=None, redoc_url=None)


class Job(BaseModel):
    target: str


class RequestJob(Job):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    url: str
    body: str = Field(default="", max_length=10_000)
    content_type: ContentType = "application/json"
    token: Token = ""


def _address(target: str) -> str:
    if target not in LabSettings().lab_targets:
        raise OutOfScope(f"{target} isn't a lab target")
    address = socket.gethostbyname(target.rsplit(":", 1)[0])
    if not any(ipaddress.ip_address(address) in network for network in LAB_NETWORKS):
        raise OutOfScope(f"{target} points to {address}, which is outside the lab")
    return address


def _send(job: RequestJob) -> dict[str, Any]:
    path = path_in_scope(job.url, job.target)
    # "close" because some servers send less than they announce. Then we'd sit there waiting for the rest.
    headers = {"Host": job.target, "User-Agent": "SentinelAI", "Connection": "close"}
    if job.body:
        headers["Content-Type"] = job.content_type
    if job.token:
        headers["Authorization"] = f"Bearer {job.token}"
    # Connects to the address that was just checked. Looking the name up again could give a different one.
    connection = http.client.HTTPConnection(_address(job.target), int(job.target.rsplit(":", 1)[1]), timeout=TIMEOUT)
    alarm = threading.Timer(TIMEOUT, lambda: line.shutdown(socket.SHUT_RDWR))
    try:
        connection.connect()
        line = connection.sock  # kept here, because the connection forgets it once the headers are in
        alarm.start()  # the timeout above starts again with every byte that arrives, this one doesn't
        connection.request(job.method, path, job.body.encode() or None, headers)
        response = connection.getresponse()  # http.client never follows redirects
        body = response.read(MAX_BODY + 1)
        if not alarm.is_alive():
            raise TimeoutError(f"no complete answer after {TIMEOUT} seconds")
        return {
            "status": response.status,
            "headers": {
                name[:100]: ", ".join(response.headers.get_all(name, []))[:1000] for name in list(response.headers)[:50]
            },
            "body": body[:MAX_BODY].decode(errors="replace"),
            "truncated": len(body) > MAX_BODY,
        }
    finally:
        alarm.cancel()
        connection.close()


def _refusal_or_error(e: Exception) -> dict[str, Any]:
    # Cut short, because the target can put anything into an error
    return {"blocked": str(e)} if isinstance(e, OutOfScope) else {"error": f"The request failed: {str(e)[:300]}"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/request")
def request(job: RequestJob) -> dict[str, Any]:
    try:
        return _send(job)
    except (OutOfScope, OSError, http.client.HTTPException, ValueError) as e:
        return _refusal_or_error(e)


@app.post("/paths")
def paths(job: Job) -> dict[str, Any]:
    """Tries common paths. Many apps answer every unknown path with the same page, so that page doesn't count."""

    def get(path: str) -> dict[str, Any]:
        time.sleep(0.05)  # be gentle: this must not turn into a flood
        return _send(RequestJob(target=job.target, method="GET", url=path))

    try:
        unknown = get(f"/{secrets.token_hex(8)}")
        found, tried = [], 0
        deadline = time.monotonic() + SEARCH_TIME
        for path in COMMON_PATHS:
            if time.monotonic() > deadline:
                break
            tried += 1
            try:
                page = get(path)
            except (OSError, http.client.HTTPException):
                continue  # one broken page says nothing about the others
            if page["status"] != 404 and (page["status"], page["body"]) != (unknown["status"], unknown["body"]):
                found.append({"path": path, "status": page["status"], "type": page["headers"].get("Content-Type", "")})
        return {"found": found, "tried": tried}
    except (OutOfScope, OSError, http.client.HTTPException) as e:
        return _refusal_or_error(e)
