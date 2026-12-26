from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_read_only_db
from app.deps import get_current_user
from app.models import User
from app.routers.engagements import list_own
from app.schemas import HelperIn, HelperOut
from app.services import RunFailed, helper

router = APIRouter(prefix="/api", tags=["helper"])


@router.post("/helper")
def ask(body: HelperIn, user: User = Depends(get_current_user), db: Session = Depends(get_read_only_db)) -> HelperOut:
    """Answers with words and buttons. Nothing changes here: a click on a button goes to the other endpoints."""
    try:
        return helper.answer(db, user.id, list_own(user, db), body)
    except helper.NotNow as e:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(e)) from None
    except RunFailed as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from None
