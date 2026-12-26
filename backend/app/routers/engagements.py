from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import AuditEvent, Engagement, Finding, Run, User, utcnow
from app.schemas import AuditOut, EngagementIn, EngagementListOut, EngagementOut
from app.services import agent, audit

router = APIRouter(prefix="/api", tags=["engagements"])


def own_engagement(
    engagement_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Engagement:
    """The same 404 for "not yours" and "doesn't exist", so strangers can't find out which IDs are real."""
    engagement = db.scalar(select(Engagement).where(Engagement.id == engagement_id, Engagement.owner_id == user.id))
    if engagement is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return engagement


@router.get("/targets")
def targets(_: User = Depends(get_current_user)) -> list[str]:
    return get_settings().lab_targets


@router.post("/engagements", response_model=EngagementOut, status_code=status.HTTP_201_CREATED)
def create(body: EngagementIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Engagement:
    engagement = Engagement(owner_id=user.id, name=body.name, target=body.target)
    db.add(engagement)
    db.flush()
    audit.record(db, engagement.id, user.id, "engagement created", {"name": body.name, "target": body.target})
    db.commit()
    return engagement


@router.get("/engagements", response_model=list[EngagementListOut])
def list_own(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    runs = select(Run.status).where(Run.engagement_id == Engagement.id).order_by(Run.started_at.desc())
    newest = runs.limit(1).scalar_subquery()
    # Sorted here and not in the browser, or the limit could cut off an old engagement that waits for a person.
    urgent_first = case({"waiting": 0, "running": 1}, value=newest, else_=2)
    own = select(Engagement, newest).where(Engagement.owner_id == user.id)
    rows = db.execute(own.order_by(urgent_first, Engagement.created_at.desc()).limit(100)).all()

    findings: dict[str, dict[str, int]] = {engagement.id: {} for engagement, _ in rows}
    kind = (Finding.engagement_id, Finding.severity)
    counts = select(*kind, func.count()).where(Finding.engagement_id.in_(findings)).group_by(*kind)
    for engagement_id, severity, count in db.execute(counts):
        findings[engagement_id][severity] = count
    return [
        {**EngagementOut.model_validate(e).model_dump(), "status": state, "findings": findings[e.id]}
        for e, state in rows
    ]


@router.get("/engagements/{engagement_id}", response_model=EngagementOut)
def read(engagement: Engagement = Depends(own_engagement)) -> Engagement:
    return engagement


@router.post("/engagements/{engagement_id}/close", response_model=EngagementOut)
def close(engagement: Engagement = Depends(own_engagement), db: Session = Depends(get_db)) -> Engagement:
    """There is no delete: that would take the audit log with it."""
    just_closed = db.scalar(
        update(Engagement)
        .where(Engagement.id == engagement.id, Engagement.closed_at.is_(None))
        .values(closed_at=utcnow())
        .returning(Engagement.id)
    )
    if just_closed:
        agent.stop(db, engagement.id, engagement.owner_id)
        audit.record(db, engagement.id, engagement.owner_id, "engagement closed", {})
    db.commit()
    db.refresh(engagement)
    return engagement


@router.get("/engagements/{engagement_id}/audit", response_model=AuditOut)
def read_audit(engagement: Engagement = Depends(own_engagement), db: Session = Depends(get_db)) -> dict[str, object]:
    events = select(AuditEvent).where(
        AuditEvent.engagement_id == engagement.id, AuditEvent.seq <= engagement.audit_count
    )
    return {
        "broken_at": audit.first_broken_entry(db, engagement),
        "events": list(db.scalars(events.order_by(AuditEvent.seq))),
    }
