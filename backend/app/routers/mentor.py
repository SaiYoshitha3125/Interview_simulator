"""Dedicated RBAC Mentor Portal: mentors sign in with their own credentials and can ONLY
access bookings, live interviews, and sessions assigned to them."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from .. import realtime, services
from ..db import get_db
from ..ml import analyze_interview_skillset
from ..models import (BeliefState, Booking, ChatMessage, InterviewSession, Mentor, Question,
                      ScheduledInterview, Student, Submission)
from ..schemas import ChatMessageIn, MentorLoginIn
from ..security import create_token, rate_check, rate_fail, rate_reset, require_mentor, verify_password
from ..timeutil import iso
from .live import _ensure_booking_session, _ensure_scheduled_session, _load_chat, _save_chat, _scheduled_view
from .platform import build_replay_payload
from .student import booking_view

router = APIRouter(prefix="/api/mentor", tags=["mentor"])


def _mentor_owns_session(db: Session, mentor: Mentor, sid: str) -> InterviewSession:
    sess = db.get(InterviewSession, sid)
    if not sess:
        raise HTTPException(404, "Session not found")
    owns_si = db.exec(
        select(ScheduledInterview).where(ScheduledInterview.session_id == sid, ScheduledInterview.mentor_id == mentor.id)
    ).first()
    owns_bk = db.exec(
        select(Booking).where(Booking.interview_session_id == sid, Booking.mentor_id == mentor.id)
    ).first()
    if not owns_si and not owns_bk:
        raise HTTPException(403, "You only have access to interviews assigned to you.")
    return sess


@router.post("/login")
def mentor_login(body: MentorLoginIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    rate_check("mentor:" + email)
    m = db.exec(select(Mentor).where(Mentor.email == email)).first()
    if not m or not m.is_active or not m.password_hash or not verify_password(body.password, m.password_hash):
        rate_fail("mentor:" + email)
        raise HTTPException(401, "Wrong mentor email or password")
    rate_reset("mentor:" + email)
    services.log_audit(db, "mentor", m.name, "mentor_login", str(m.id))
    return {"token": create_token(str(m.id), "mentor", hours=24), "mentor": {"id": m.id, "name": m.name, "email": m.email, "bio": m.bio}}


@router.get("/me")
def mentor_me(m: Mentor = Depends(require_mentor)):
    return {"id": m.id, "name": m.name, "email": m.email, "bio": m.bio, "course_ids": m.course_ids}


@router.get("/bookings")
def mentor_bookings(m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    rows = db.exec(select(Booking).where(Booking.mentor_id == m.id)).all()
    out = []
    for b in rows:
        st = db.get(Student, b.student_id)
        out.append({**booking_view(db, b), "student_name": st.name if st else "", "student_email": st.email if st else ""})
    return sorted(out, key=lambda x: x["start_at"], reverse=True)


@router.get("/bookings/{bid}")
def mentor_get_booking(bid: int, m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b or b.mentor_id != m.id:
        raise HTTPException(404, "Booking not found")
    st = db.get(Student, b.student_id)
    return {**booking_view(db, b), "student_name": st.name if st else "", "student_email": st.email if st else ""}


@router.get("/bookings/{bid}/chat")
def mentor_booking_chat(bid: int, m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b or b.mentor_id != m.id:
        raise HTTPException(404, "Booking not found")
    return _load_chat(db, f"booking:{bid}")


@router.post("/bookings/{bid}/chat")
def mentor_booking_post_chat(bid: int, body: ChatMessageIn, m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b or b.mentor_id != m.id:
        raise HTTPException(404, "Booking not found")
    saved = _save_chat(db, f"booking:{bid}", "interviewer", m.name, body.text)
    realtime.hub.broadcast_sync(f"booking:{bid}", {"type": "chat_message", "message": saved})
    return saved


@router.post("/bookings/{bid}/launch")
def mentor_launch_booking(bid: int, m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b or b.mentor_id != m.id:
        raise HTTPException(404, "Booking not found")
    if b.session_type != "live_interview":
        raise HTTPException(400, "This booking is a mentor chat, not a live coding interview.")
    sess = _ensure_booking_session(db, b)
    services.log_audit(db, "mentor", m.name, "launch_booking_interview", sess.id, {"booking_id": bid})
    return {"session_id": sess.id, "booking": booking_view(db, b)}


@router.get("/live-interviews")
def mentor_live_interviews(m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    rows = db.exec(
        select(ScheduledInterview).where(ScheduledInterview.mentor_id == m.id)
        .order_by(ScheduledInterview.scheduled_at.desc())
    ).all()
    return [_scheduled_view(db, r) for r in rows]


@router.post("/live-interviews/{si_id}/launch")
def mentor_launch_live_interview(si_id: int, m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    si = db.get(ScheduledInterview, si_id)
    if not si or si.mentor_id != m.id:
        raise HTTPException(404, "Scheduled interview not found")
    sess = _ensure_scheduled_session(db, si)
    services.log_audit(db, "mentor", m.name, "launch_live_interview", sess.id, {"scheduled_interview_id": si_id})
    return {"session_id": sess.id, "interview": _scheduled_view(db, si)}


@router.get("/sessions/{sid}")
def mentor_session_detail(sid: str, m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)) -> Dict[str, Any]:
    s = _mentor_owns_session(db, m, sid)
    names = services.subject_names(db)
    titles = {q.id: q.title for q in db.exec(select(Question)).all()}
    subs = db.exec(select(Submission).where(Submission.session_id == sid).order_by(Submission.id)).all()
    traj = db.exec(select(BeliefState).where(BeliefState.session_id == sid).order_by(BeliefState.id)).all()
    chat = db.exec(select(ChatMessage).where(ChatMessage.room_id == f"session:{sid}").order_by(ChatMessage.id.asc())).all()
    cur_q = db.get(Question, s.current_question_id) if s.current_question_id else None
    room_id = f"session:{sid}"
    cached = realtime.hub.get_code(room_id)
    return {
        "session": {"id": s.id, "candidate_name": s.candidate_name, "candidate_email": s.candidate_email, "status": s.status,
                    "started_at": iso(s.started_at), "ended_at": iso(s.ended_at), "n_max": s.n_max,
                    "is_live_proctored": bool(s.is_live_proctored), "interviewer_name": s.interviewer_name or m.name},
        "current_question": {"id": cur_q.id, "title": cur_q.title, "subject": names.get(cur_q.subject_id, ""),
                             "prompt": cur_q.prompt, "function_name": cur_q.function_name,
                             "starter_code": cur_q.starter_code} if cur_q else None,
        "live_code": cached or {"question_id": s.live_question_id or s.current_question_id,
                                "code": s.live_code or (cur_q.starter_code if cur_q else ""),
                                "cursor_line": s.live_cursor_line or 1, "cursor_col": s.live_cursor_col or 1},
        "last_run": realtime.hub.get_run(room_id),
        "chat": [{"id": x.id, "sender_role": x.sender_role, "sender_name": x.sender_name, "text": x.text, "created_at": iso(x.created_at)} for x in chat],
        "beliefs": services.beliefs_view(db, s),
        "submissions": [{"id": x.id, "question": titles.get(x.question_id, ""), "subject": names.get(x.subject_id, ""),
                         "verdict": x.verdict, "r": x.graded_response, "omega": x.omega, "code": x.code,
                         "faults": x.feature_vector.get("faults", []), "T": x.feature_vector.get("T"),
                         "A": x.feature_vector.get("A"), "E": x.feature_vector.get("E"),
                         "ml_code": x.feature_vector.get("ml_code"),
                         "ml_integrity": (x.behavioral_signals or {}).get("ml_integrity"),
                         "telemetry": x.behavioral_signals, "created_at": iso(x.created_at)} for x in subs],
        "trajectory": [{"step": i + 1, "subject": names.get(b.subject_id, ""), "mu": b.mu, "sigma": b.sigma} for i, b in enumerate(traj)],
    }


@router.get("/sessions/{sid}/ml-analysis")
def mentor_session_ml(sid: str, m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    s = _mentor_owns_session(db, m, sid)
    return analyze_interview_skillset(db, s)


@router.get("/sessions/{sid}/replay")
def mentor_session_replay(sid: str, m: Mentor = Depends(require_mentor), db: Session = Depends(get_db)):
    s = _mentor_owns_session(db, m, sid)
    return build_replay_payload(db, s)
