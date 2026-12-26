import logging
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint

from app.config import get_settings
from app.db import check_migrations
from app.logs import configure_logging, request_id
from app.routers import auth, engagements, health, helper, runs
from app.services import agent

configure_logging()
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
    check_migrations()
    agent.fail_interrupted()
    yield


settings = get_settings()

app = FastAPI(
    title="SentinelAI API",
    version="0.1.0",
    lifespan=lifespan,
    # No public API docs outside dev
    docs_url="/api/docs" if settings.env == "dev" else None,
    openapi_url="/api/openapi.json" if settings.env == "dev" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # explicit allowlist, never "*" with credentials
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)
# Any website can point its own name at this machine (DNS rebinding). Its pages could then use the app like our own.
# In Docker the frontend checks the name, and calls this one "backend".
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "backend"])


@app.exception_handler(RequestValidationError)
async def refuse_input(_: Request, e: RequestValidationError) -> JSONResponse:
    """Like FastAPI's own, but without repeating the input: it can be a password, or characters we can't send back."""
    return JSONResponse({"detail": [{k: error[k] for k in ("type", "loc", "msg")} for error in e.errors()]}, 422)


@app.middleware("http")
async def wrap_request(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Request ID, one log line and security headers for every request."""
    rid = uuid.uuid4().hex  # always ours: an ID sent by the client could be fake
    request_id.set(rid)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unexpected error")
        response = JSONResponse({"detail": "Internal error", "request_id": rid}, status_code=500)
    if request.url.path != "/api/health":  # Docker asks every 10 seconds
        # No query string, headers or body: they can hold tokens and personal data.
        fields = {"method": request.method, "path": request.url.path, "status": response.status_code}
        log.info("request", extra={"fields": {**fields, "ms": round((time.perf_counter() - start) * 1000)}})
    response.headers["X-Request-ID"] = rid
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    if settings.cookie_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(engagements.router)
app.include_router(runs.router)
app.include_router(helper.router)
