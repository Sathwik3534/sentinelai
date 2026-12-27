import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Dialect,
    ForeignKey,
    Index,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """SQLite drops the time zone. Everything we store is UTC, so this puts it back."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value.replace(tzinfo=UTC) if value and not value.tzinfo else value


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class RefreshToken(Base):
    """Only the SHA-256 of each refresh token is stored. A DB leak does not yield usable sessions.

    `family_id` ties every rotated descendant of one login together. If an already-rotated
    token is presented again, someone has a stolen copy, so the whole family is revoked.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    replaced_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)

    user: Mapped[User] = relationship(back_populates="refresh_tokens")


class EmailCode(Base):
    """A code that we mailed and that hasn't come back yet. A new account is only this row until then."""

    __tablename__ = "email_codes"

    ticket_hash: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 of what the asking browser has
    purpose: Mapped[str] = mapped_column(String(10))  # "register" or "reset"
    email: Mapped[str] = mapped_column(String(320), index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))  # of the new account
    code_hash: Mapped[str] = mapped_column(String(255))  # as slow as a password's: a code is short enough to guess
    tries_left: Mapped[int] = mapped_column(default=5)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Engagement(Base):
    """One authorised test of one lab target. The target never changes: a wider scope means a new engagement."""

    __tablename__ = "engagements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    target: Mapped[str] = mapped_column(String(255))  # "host:port"
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    audit_count: Mapped[int] = mapped_column(default=0)
    audit_seal: Mapped[str] = mapped_column(String(64), default="")


class AuditEvent(Base):
    """Append-only: triggers in the migration refuse UPDATE and DELETE. Written only by app/services/audit.py."""

    __tablename__ = "audit_events"
    __table_args__ = (UniqueConstraint("engagement_id", "seq"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"))
    seq: Mapped[int]
    at: Mapped[datetime] = mapped_column(UTCDateTime)
    actor: Mapped[str] = mapped_column(String(36))  # a user id, or "agent"
    action: Mapped[str] = mapped_column(String(40))
    detail: Mapped[dict[str, Any]] = mapped_column(JSON)
    signature: Mapped[str] = mapped_column(String(64))


class Run(Base):
    """One go at an engagement by the agent. Saved after every step, so a person can take their time to decide."""

    __tablename__ = "runs"
    __table_args__ = (
        # One active run per engagement, no matter how fast someone clicks "Start"
        Index("one_active_run", "engagement_id", unique=True, sqlite_where=text("status IN ('running', 'waiting')")),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="running")  # or waiting, done, failed, stopped
    demo: Mapped[bool]
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSON)  # the conversation with the model
    pending: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))  # waits for a person's yes or no
    steps: Mapped[int] = mapped_column(default=0)
    cost: Mapped[float] = mapped_column(default=0)  # in dollars
    summary: Mapped[str | None] = mapped_column(Text)  # the agent's last words, or why it failed
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class Finding(Base):
    """A security problem the agent reported. Everything in it comes from the model, so show it only as plain text."""

    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    title: Mapped[str] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(10))
    endpoint: Mapped[str] = mapped_column(String(300))
    evidence: Mapped[str] = mapped_column(Text)
    steps: Mapped[str] = mapped_column(Text)
    fix: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
