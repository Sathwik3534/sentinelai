from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """On its own so migrations can run without being handed the app's secrets."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="SENTINEL_", extra="ignore")

    database_url: str = "sqlite:///./data/sentinel.db"


class LabSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="SENTINEL_", extra="ignore")

    # The only places the agent may ever touch, as "host:port"
    lab_targets: list[str] = ["juice-shop:3000"]


class Settings(DatabaseSettings, LabSettings):
    env: str = "dev"

    # Signs the audit log. Separate from the JWT secret, so replacing that one doesn't invalidate old logs.
    audit_key: str = Field(..., min_length=32)

    # JWT access tokens (short-lived, held in memory by the frontend)
    jwt_secret: str = Field(..., min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "sentinelai"
    jwt_audience: str = "sentinelai-api"
    access_token_ttl_seconds: int = 15 * 60

    # Opaque refresh tokens (httpOnly cookie, rotated on every use)
    refresh_token_ttl_seconds: int = 7 * 24 * 60 * 60
    refresh_cookie_name: str = "sentinel_rt"
    refresh_cookie_path: str = "/api/auth"
    cookie_secure: bool = True

    # Origins allowed to call the API with credentials
    cors_origins: list[str] = ["http://localhost:3000"]

    # Brute-force protection on /login
    login_max_attempts: int = 5
    login_window_seconds: int = 15 * 60

    @field_validator("jwt_secret", "audit_key")
    @classmethod
    def reject_placeholder_secret(cls, v: str) -> str:
        if "change-me" in v.lower():
            raise ValueError("still the placeholder from .env.example; generate a real one")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
