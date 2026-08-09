# backend/routers/history.py

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from backend import models, schemas
from backend.database import get_db
from backend.deps import get_current_user
from backend.pdf import render_report_pdf

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=list[schemas.ResearchSessionSummary])
def list_history(current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(models.ResearchSession)
        .filter(models.ResearchSession.user_id == current_user.id)
        .order_by(models.ResearchSession.created_at.desc())
        .all()
    )


def _get_owned_session(session_id: str, current_user: models.User, db: Session) -> models.ResearchSession:
    session = (
        db.query(models.ResearchSession)
        .filter(models.ResearchSession.id == session_id, models.ResearchSession.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Research session not found")
    return session


@router.get("/{session_id}", response_model=schemas.ResearchSessionOut)
def get_report(session_id: str, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _get_owned_session(session_id, current_user, db)


@router.get("/{session_id}/pdf")
def get_report_pdf(session_id: str, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = _get_owned_session(session_id, current_user, db)
    if session.status != "completed":
        raise HTTPException(status_code=409, detail="Report is not finished yet")

    pdf_bytes = render_report_pdf(session.topic, session.draft, session.sources)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="report_{session.id}.pdf"'},
    )
