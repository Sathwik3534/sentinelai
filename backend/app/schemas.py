from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from app.config import get_settings


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105  (a label, not a secret)
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    created_at: datetime


class EngagementIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    target: str

    @field_validator("target")
    @classmethod
    def only_the_lab(cls, v: str) -> str:
        if v not in get_settings().lab_targets:
            raise ValueError("not a lab target")
        return v


class EngagementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    target: str
    created_at: datetime
    closed_at: datetime | None


class EngagementListOut(EngagementOut):
    status: str | None  # of its newest run, None if there was none
    findings: dict[str, int]  # how many of each severity


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seq: int
    at: datetime
    actor: str
    action: str
    detail: dict[str, Any]


class AuditOut(BaseModel):
    broken_at: int | None  # the first entry that someone changed or removed, or whose finding they changed
    events: list[AuditEventOut]


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: str
    demo: bool
    pending: dict[str, Any] | None
    steps: int
    max_steps: int = Field(default_factory=lambda: get_settings().run_max_steps)
    cost: float
    summary: str | None
    started_at: datetime
    finished_at: datetime | None


class LimitsOut(BaseModel):
    demo: bool  # no API key, so the free demo script does the testing
    max_steps: int
    max_usd: float


class DecisionIn(BaseModel):
    step: int = Field(ge=0, le=1000)  # the run's `steps` when the person saw the request
    approve: bool


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    severity: str
    endpoint: str
    evidence: str
    steps: str
    fix: str
    created_at: datetime
