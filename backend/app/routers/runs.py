from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import Engagement, Finding, Run, User, utcnow
from app.routers.engagements import own_engagement
from app.schemas import DecisionIn, FindingOut, LimitsOut, RunOut
from app.services import agent, audit, report

router = APIRouter(prefix="/api", tags=["runs"])


def own_run(run_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Run:
    own = select(Run).join(Engagement, Run.engagement_id == Engagement.id).where(Engagement.owner_id == user.id)
    run = db.scalar(own.where(Run.id == run_id))
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return run


@router.get("/limits")
def limits(_: User = Depends(get_current_user)) -> LimitsOut:
    """So people know what a run can cost before they start one."""
    s = get_settings()
    return LimitsOut(demo=not s.anthropic_api_key.get_secret_value(), max_steps=s.run_max_steps, max_usd=s.run_max_usd)


@router.post("/engagements/{engagement_id}/runs", response_model=RunOut, status_code=status.HTTP_201_CREATED)
def start(engagement: Engagement = Depends(own_engagement), db: Session = Depends(get_db)) -> Run:
    settings = get_settings()
    demo = not settings.anthropic_api_key.get_secret_value()
    # First, because it locks: nobody can close the engagement or start another run while we check.
    audit.record(db, engagement.id, engagement.owner_id, "run started", {"demo": demo})
    if db.scalar(select(Engagement.closed_at).where(Engagement.id == engagement.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This engagement is closed")
    of_this_user = select(func.count(Run.id)).join(Engagement, Run.engagement_id == Engagement.id)
    today = of_this_user.where(
        Engagement.owner_id == engagement.owner_id, Run.started_at > utcnow() - timedelta(days=1)
    )
    if (db.scalar(today) or 0) >= settings.runs_per_day:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Only {settings.runs_per_day} runs a day")
    run = Run(engagement_id=engagement.id, demo=demo, messages=agent.first_message(engagement))
    db.add(run)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "The agent is already working on this engagement") from None
    agent.launch(run.id)
    return run


@router.get("/engagements/{engagement_id}/runs", response_model=list[RunOut])
def list_runs(engagement: Engagement = Depends(own_engagement), db: Session = Depends(get_db)) -> list[Run]:
    newest_first = select(Run).where(Run.engagement_id == engagement.id).order_by(Run.started_at.desc())
    return list(db.scalars(newest_first.options(defer(Run.messages)).limit(50)))


@router.post("/runs/{run_id}/decision", response_model=RunOut)
def decide(body: DecisionIn, run: Run = Depends(own_run), db: Session = Depends(get_db)) -> Run:
    # One statement, so only one of two clicks counts. The step makes sure it's the request the person was looking at.
    request = db.scalar(
        update(Run)
        .where(Run.id == run.id, Run.status == "waiting", Run.steps == body.step)
        .values(status="running")
        .returning(Run.pending)
    )
    if request is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This request isn't waiting for a decision any more")
    owner = db.get_one(Engagement, run.engagement_id).owner_id
    decision = "approved" if body.approve else "declined"
    audit.record(db, run.engagement_id, owner, decision, {"method": request["method"], "url": request["url"]})
    db.commit()
    agent.launch(run.id, body.approve)
    return run


@router.post("/runs/{run_id}/stop", response_model=RunOut)
def stop(run: Run = Depends(own_run), db: Session = Depends(get_db)) -> Run:
    agent.stop(db, run.engagement_id, db.get_one(Engagement, run.engagement_id).owner_id)
    db.commit()
    db.refresh(run)
    return run


@router.get("/engagements/{engagement_id}/findings", response_model=list[FindingOut])
def list_findings(engagement: Engagement = Depends(own_engagement), db: Session = Depends(get_db)) -> list[Finding]:
    found = select(Finding).where(Finding.engagement_id == engagement.id).order_by(Finding.created_at)
    return list(db.scalars(found))


@router.get("/engagements/{engagement_id}/report")
def read_report(engagement: Engagement = Depends(own_engagement), db: Session = Depends(get_db)) -> str:
    """The report as Markdown. It's sent as a JSON string, so a browser never shows it as a page of ours."""
    return report.write(engagement, list_findings(engagement, db), audit.first_broken_entry(db, engagement))
