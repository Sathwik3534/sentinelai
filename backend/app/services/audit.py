"""A log of everything done in an engagement. Each entry is signed together with the one before it.

Changing, removing or reordering an entry breaks its signature. The key isn't in the database, so someone who can
write to the database still can't sign their changes.
Not covered: swapping the whole database for an older copy. That needs the newest signature kept somewhere else too.
"""

import hashlib
import hmac
import json
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditEvent, Engagement, utcnow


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


def first_broken_entry(db: Session, engagement: Engagement) -> int | None:
    """None if nobody touched the log, else the number of the first entry that is changed or missing."""
    previous, count = "", 0
    for event in db.scalars(
        select(AuditEvent)
        .where(AuditEvent.engagement_id == engagement.id, AuditEvent.seq <= engagement.audit_count)
        .order_by(AuditEvent.seq)
    ):
        if event.seq != count + 1 or not hmac.compare_digest(event.signature, _signature(event, previous)):
            return count + 1
        previous, count = event.signature, count + 1
    # An empty log is broken too: creating an engagement always writes the first entry.
    intact = count > 0 and hmac.compare_digest(engagement.audit_seal, _sign("end", count, previous))
    return None if intact else count + 1
