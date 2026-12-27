import re
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator
from pydantic_core import PydanticCustomError

from app.config import get_settings

Email = Annotated[EmailStr, AfterValidator(str.lower)]
NewPassword = Annotated[str, Field(min_length=12, max_length=128)]


class RegisterIn(BaseModel):
    email: Email
    password: NewPassword


class LoginIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class ForgotIn(BaseModel):
    email: Email


class CodeSentOut(BaseModel):
    ticket: str  # for the browser that asked. A code is worth nothing without it
    in_log: bool  # there is no mail server, so the mail is in the backend's log


def _as_mailed(typed: str) -> str:
    code = re.sub(r"[^A-Z0-9]", "", typed.upper())
    if len(code) != 8:
        raise PydanticCustomError("code_length", "A code has 8 characters")  # the page shows this sentence
    return code


class CodeIn(BaseModel):
    ticket: str = Field(max_length=100)
    code: Annotated[str, Field(max_length=40), AfterValidator(_as_mailed)]


class ResetIn(CodeIn):
    password: NewPassword


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105  (a label, not a secret)
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    created_at: datetime


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class EngagementIn(BaseModel):
    name: Name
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


class HelperMessage(BaseModel):
    who: Literal["you", "helper"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class HelperIn(BaseModel):
    messages: list[HelperMessage] = Field(min_length=1, max_length=40)  # the whole chat, the server doesn't keep it
    engagement_id: str | None = None  # the one on the screen

    @field_validator("messages")
    @classmethod
    def ends_with_a_question(cls, v: list[HelperMessage]) -> list[HelperMessage]:
        if v[-1].who != "you":
            raise ValueError("the last message has to be the user's")
        return v


class HelperButton(BaseModel):
    """What the helper suggests. The browser does it when the person clicks, with the person's own login."""

    # Never an answer to a request of the agent. Closing isn't here either, because that can't be undone.
    action: Literal["open", "start", "stop", "report", "create"]
    engagement_id: str | None  # None for "create"
    name: str  # of the engagement
    start: bool = False  # only for "create": start the agent right away


class HelperOut(BaseModel):
    text: str
    buttons: list[HelperButton] = Field(default_factory=list)
    demo: bool = False  # no API key, so a script has answered
    cost: float = 0  # in dollars
