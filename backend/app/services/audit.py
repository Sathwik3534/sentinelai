"""A log of everything done in an engagement. Each entry is signed together with the one before it.

Changing, removing or reordering an entry breaks its signature. The key isn't in the database, so someone who can
write to the database still can't sign their changes. The engagement, its finished runs and its findings are compared
with their entries in the log.
Not covered: putting back an older copy, or deleting an engagement together with its log. That needs the newest
signatures kept somewhere else too.
"""

import hashlib
import hmac
import json
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, defer

from app.config import get_settings
from app.models import AuditEvent, Engagement, Finding, Run, utcnow


def _sign(*parts: object) -> str:
    message = json.dumps(parts, sort_keys=True).encode()
    return hmac.new(get_settings().audit_key.encode(), message, hashlib.sha256).hexdigest()


def _signature(e: AuditEvent, previous: str) -> str:
    return _sign(previous, e.engagement_id, e.seq, e.at.isoformat(), e.actor, e.action, e.detail)


def record(db: Session, engagement_id: str, actor: str, action: str, detail: dict[str, Any]) -> None:
    """Adds an entry. The caller commits it together with the thing it describes."""
    # First, because it locks: parallel entries queue up here and each gets its own number.
    seq = db.execute(
        update(Engagement)
        .where(Engagement.id == engagement_id)
        .values(audit_count=Engagement.audit_count + 1)
        .returning(Engagement.audit_count)
    ).scalar_one()
    previous = db.scalar(
        select(AuditEvent.signature).where(AuditEvent.engagement_id == engagement_id, AuditEvent.seq == seq - 1)
    )
    event = AuditEvent(engagement_id=engagement_id, seq=seq, at=utcnow(), actor=actor, action=action, detail=detail)
    event.signature = _signature(event, previous or "")
    db.add(event)
    # The seal covers how many entries there are, so cutting off the newest ones shows as well.
    seal = _sign("end", seq, event.signature)
    db.execute(update(Engagement).where(Engagement.id == engagement_id).values(audit_seal=seal))
    db.flush()


def _same(stored: object, expected: str) -> bool:
    # As bytes, because compare_digest refuses text with accents, and someone may have put anything into the database
    return hmac.compare_digest(str(stored).encode(), expected.encode())


def _still_says(row: Any, logged: dict[str, Any]) -> bool:
    now = {name: getattr(row, name, value) for name, value in logged.items()}
    return {name: round(value, 4) if isinstance(value, float) else value for name, value in now.items()} == logged


def first_broken_entry(db: Session, engagement: Engagement) -> int | None:
    """None if everything matches, else the number of the first entry that was changed or that isn't true any more."""
    findings: list[Any] = list(db.scalars(select(Finding).where(Finding.engagement_id == engagement.id)))
    own_runs = select(Run).where(Run.engagement_id == engagement.id).options(defer(Run.messages))
    runs: list[Any] = list(db.scalars(own_runs))
    described = {"engagement created": [engagement], "finding": findings, "run done": runs, "run failed": runs}
    previous, count = "", 0
    for event in db.scalars(
        select(AuditEvent)
        .where(AuditEvent.engagement_id == engagement.id, AuditEvent.seq <= engagement.audit_count)
        .order_by(AuditEvent.seq)
    ):
        if event.seq != count + 1 or not _same(event.signature, _signature(event, previous)):
            return count + 1
        if event.action in described:
            rows = described[event.action]
            same = [row for row in rows if _still_says(row, event.detail)]
            if not same:
                return count + 1
            rows.remove(same[0])
        previous, count = event.signature, count + 1
    # An empty log is broken too: creating an engagement always writes the first entry.
    if count == 0 or count != engagement.audit_count or not _same(engagement.audit_seal, _sign("end", count, previous)):
        return count + 1
    # What has no entry was put there by someone else, unless the agent saved it while we were reading
    without_entry = findings or [run for run in runs if run.status in ("done", "failed")]
    entries = db.scalar(select(Engagement.audit_count).where(Engagement.id == engagement.id))
    return count + 1 if without_entry and entries == count else None
