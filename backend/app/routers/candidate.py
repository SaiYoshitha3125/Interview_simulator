from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlmodel import Session

from .. import ledger, services
from ..db import get_db
from ..models import InterviewSession, Student
from ..schemas import RunIn, SessionStart, SubmitIn
from ..security import optional_student

router = APIRouter(prefix="/api", tags=["candidate"])


def _auth(session_id: str, x_session_token: str = Header(default=""), db: Session = Depends(get_db),
          student: Optional[Student] = Depends(optional_student)) -> InterviewSession:
    sess = db.get(InterviewSession, session_id)
    owner = bool(student and sess and sess.student_id == student.id)      # signed-in students can reopen their own sessions
    if not sess or not ((x_session_token and x_session_token == sess.access_token) or owner):
        raise HTTPException(404, "Interview session not found")
    return sess


@router.get("/public/config")
def public_config(db: Session = Depends(get_db)):
    s = services.get_settings(db)
    return {"title": s["title"], "allow_open_sessions": s["allow_open_sessions"]}


@router.get("/courses")
def courses(db: Session = Depends(get_db)):
    return services.course_summaries(db)


@router.get("/public-key")
def public_key():
    return {"algorithm": "Ed25519", "public_key": ledger.public_key_hex()}


@router.post("/sessions")
def start(body: SessionStart, db: Session = Depends(get_db)):
    try:
        sess = services.start_session(db, body.name.strip(), body.email.strip(), body.invite_code, body.course_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"session_id": sess.id, "access_token": sess.access_token}


@router.get("/sessions/{session_id}")
def state(sess: InterviewSession = Depends(_auth), db: Session = Depends(get_db)):
    return services.current_state(db, sess)


@router.post("/sessions/{session_id}/run")
def run(body: RunIn, sess: InterviewSession = Depends(_auth), db: Session = Depends(get_db)):
    try:
        return services.run_only(db, sess, body.question_id, body.code, language=body.language)
    except services.Conflict as e:
        raise HTTPException(409, str(e))


@router.post("/sessions/{session_id}/submit")
def submit(body: SubmitIn, sess: InterviewSession = Depends(_auth), db: Session = Depends(get_db)):
    try:
        return services.submit(db, sess, body.question_id, body.code, body.telemetry.model_dump(), language=body.language)
    except services.Conflict as e:
        raise HTTPException(409, str(e))


@router.get("/sessions/{session_id}/report")
def report(sess: InterviewSession = Depends(_auth), db: Session = Depends(get_db)):
    if sess.status != "completed":
        raise HTTPException(409, "The interview is not finished yet")
    return services.build_report(db, sess)
