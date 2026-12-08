import secrets
from datetime import timedelta
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update
from sqlmodel import Session, func, select

from .. import services
from ..db import get_db
from ..models import Booking, Course, ExamResult, InterviewSession, Mentor, MentorSlot, Student, now
from ..schemas import BookingIn, ExamStart, RegisterIn, StudentLoginIn
from ..security import create_token, hash_password, rate_check, rate_fail, rate_reset, require_student, verify_password
from ..timeutil import as_utc, iso

router = APIRouter(prefix="/api/student", tags=["student"])


def booking_view(db: Session, b: Booking) -> Dict[str, Any]:
    slot, mentor = db.get(MentorSlot, b.slot_id), db.get(Mentor, b.mentor_id)
    course = db.get(Course, b.course_id) if b.course_id else None
    start = as_utc(slot.start_at)
    return {"id": b.id, "slot_id": b.slot_id, "mentor_id": b.mentor_id, "mentor_name": mentor.name if mentor else "",
            "start_at": iso(start), "end_at": iso(start + timedelta(minutes=slot.duration_min)), "duration_min": slot.duration_min,
            "course_id": b.course_id, "course": course.name if course else "", "topic": b.topic,
            "session_type": b.session_type or "mentor_chat", "interview_session_id": b.interview_session_id,
            "status": b.status, "meeting_link": b.meeting_link, "student_id": b.student_id}


def _auth_response(st: Student) -> Dict[str, Any]:
    return {"token": create_token(str(st.id), "student", hours=24 * 7), "student": {"id": st.id, "name": st.name, "email": st.email}}


@router.post("/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.exec(select(Student).where(Student.email == body.email)).first():
        raise HTTPException(400, "An account with this email already exists. Please sign in.")
    st = Student(name=body.name.strip(), email=body.email, password_hash=hash_password(body.password))
    db.add(st)
    db.commit()
    db.refresh(st)
    return _auth_response(st)


@router.post("/login")
def login(body: StudentLoginIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    rate_check("student:" + email)
    st = db.exec(select(Student).where(Student.email == email)).first()
    if not st or not st.is_active or not verify_password(body.password, st.password_hash):
        rate_fail("student:" + email)
        raise HTTPException(401, "Wrong email or password")
    rate_reset("student:" + email)
    return _auth_response(st)


@router.get("/me")
def me(st: Student = Depends(require_student)):
    return {"id": st.id, "name": st.name, "email": st.email}


@router.get("/courses")
def my_courses(st: Student = Depends(require_student), db: Session = Depends(get_db)):
    out = []
    for c in services.course_summaries(db):
        res = db.exec(select(ExamResult).where(ExamResult.student_id == st.id, ExamResult.course_id == c["id"])).all()
        active = db.exec(select(InterviewSession).where(InterviewSession.student_id == st.id, InterviewSession.course_id == c["id"],
                                                         InterviewSession.status == "active")).first()
        out.append({**c, "attempts": len(res), "best_score": max((r.score for r in res), default=None),
                    "active_session_id": active.id if active else None})
    return out


@router.post("/exams")
def start_exam(body: ExamStart, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    active = db.exec(select(InterviewSession).where(InterviewSession.student_id == st.id, InterviewSession.course_id == body.course_id,
                                                     InterviewSession.status == "active")).first()
    if active:
        return {"session_id": active.id, "access_token": active.access_token, "resumed": True}
    try:
        sess = services.start_session(db, st.name, st.email, None, body.course_id, st, use_resume_weights=body.use_resume_weights)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"session_id": sess.id, "access_token": sess.access_token, "resumed": False}


@router.get("/results")
def my_results(st: Student = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.exec(select(ExamResult).where(ExamResult.student_id == st.id).order_by(ExamResult.completed_at.desc())).all()
    return [{**r.model_dump(exclude={"completed_at"}), "completed_at": iso(r.completed_at)} for r in rows]


# ---------- mentors and live-meeting bookings ----------
@router.get("/mentors")
def mentors(course_id: int = 0, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    names = {c.id: c.name for c in db.exec(select(Course)).all()}
    cutoff = now() + timedelta(minutes=int(services.get_settings(db)["booking_min_notice_minutes"]))
    out = []
    for m in db.exec(select(Mentor).where(Mentor.is_active == True).order_by(Mentor.name)).all():  # noqa: E712
        if course_id and m.course_ids and course_id not in m.course_ids:
            continue
        free = db.exec(select(func.count()).select_from(MentorSlot).where(MentorSlot.mentor_id == m.id, MentorSlot.booked == False,  # noqa: E712
                                                                         MentorSlot.start_at > cutoff)).one()
        out.append({"id": m.id, "name": m.name, "bio": m.bio, "courses": [names.get(c, "") for c in m.course_ids],
                    "course_ids": m.course_ids, "free_slots": free})
    return out


@router.get("/mentors/{mid}/slots")
def mentor_slots(mid: int, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    cutoff = now() + timedelta(minutes=int(services.get_settings(db)["booking_min_notice_minutes"]))
    rows = db.exec(select(MentorSlot).where(MentorSlot.mentor_id == mid, MentorSlot.booked == False, MentorSlot.start_at > cutoff)  # noqa: E712
                   .order_by(MentorSlot.start_at).limit(300)).all()
    return [{"id": r.id, "start_at": iso(r.start_at), "duration_min": r.duration_min} for r in rows]


@router.post("/bookings")
def book(body: BookingIn, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    s = services.get_settings(db)
    slot = db.get(MentorSlot, body.slot_id)
    if not slot:
        raise HTTPException(404, "Slot not found")
    mentor = db.get(Mentor, slot.mentor_id)
    if not mentor or not mentor.is_active:
        raise HTTPException(400, "This mentor is not available")
    if as_utc(slot.start_at) < now() + timedelta(minutes=int(s["booking_min_notice_minutes"])):
        raise HTTPException(400, f"Bookings close {int(s['booking_min_notice_minutes'])} minutes before the session starts")
    if body.course_id and mentor.course_ids and body.course_id not in mentor.course_ids:
        raise HTTPException(400, "This mentor does not cover that course")
    mine = db.exec(select(Booking).where(Booking.student_id == st.id, Booking.status == "booked")).all()
    upcoming = [b for b in mine if as_utc(db.get(MentorSlot, b.slot_id).start_at) > now()]
    if len(upcoming) >= int(s["max_upcoming_bookings"]):
        raise HTTPException(400, f"You can have at most {int(s['max_upcoming_bookings'])} upcoming sessions. Cancel one first.")
    if any(db.get(MentorSlot, b.slot_id).start_at == slot.start_at for b in upcoming):
        raise HTTPException(409, "You already have a session booked at that time")
    claimed = db.execute(update(MentorSlot).where(MentorSlot.id == slot.id, MentorSlot.booked == False).values(booked=True))  # noqa: E712
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Sorry, that slot was just taken. Please pick another.")
    cid = body.course_id
    if body.session_type == "live_interview" and not cid:
        if mentor.course_ids:
            cid = mentor.course_ids[0]
        else:
            first_c = db.exec(select(Course).where(Course.is_active == True).order_by(Course.id)).first()  # noqa: E712
            cid = first_c.id if first_c else None
    link = mentor.meeting_url.strip() or f"https://meet.jit.si/Mentoring-{secrets.token_hex(6)}"
    b = Booking(slot_id=slot.id, mentor_id=mentor.id, student_id=st.id, course_id=cid, topic=body.topic.strip(),
                session_type=body.session_type, meeting_link=link)
    db.add(b)
    db.commit()
    db.refresh(b)
    return booking_view(db, b)


@router.get("/bookings")
def my_bookings(st: Student = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.exec(select(Booking).where(Booking.student_id == st.id)).all()
    views: List[Dict[str, Any]] = [booking_view(db, b) for b in rows]
    return sorted(views, key=lambda v: v["start_at"], reverse=True)


@router.post("/bookings/{bid}/cancel")
def cancel(bid: int, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b or b.student_id != st.id:
        raise HTTPException(404, "Booking not found")
    if b.status != "booked":
        raise HTTPException(400, "This booking is not active")
    slot = db.get(MentorSlot, b.slot_id)
    if as_utc(slot.start_at) <= now():
        raise HTTPException(400, "This session has already started")
    b.status, b.cancelled_at, slot.booked = "cancelled", now(), False
    db.add(b)
    db.add(slot)
    db.commit()
    return booking_view(db, b)
