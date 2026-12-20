from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint

from app import models  # noqa: F401  (register tables)
from app.config import get_settings
from app.db import Base, engine
from app.routers import auth, health


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
    # MVP: create tables on boot. Move to Alembic migrations before real data exists.
    Base.metadata.create_all(engine)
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


@app.middleware("http")
async def security_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    if settings.cookie_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


app.include_router(health.router)
app.include_router(auth.router)
