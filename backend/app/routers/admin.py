import csv
import io
import math
import secrets
import statistics
from datetime import timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlmodel import Session, func, select

from .. import ledger, realtime, sandbox, services
from ..db import get_db
from ..models import (BeliefState, Booking, ChatMessage, Course, ExamResult, Invite, InterviewSession, LedgerEvent,
                      Mentor, MentorSlot, Question, ScheduledInterview, Student, Subject, Submission, now)
from ..schemas import (BookingUpdate, CourseIn, ImportIn, InviteIn, LoginIn, MentorIn, QuestionIn, SlotsBatchIn, SubjectIn)
from ..security import check_login, create_token, hash_password, rate_check, rate_fail, rate_reset, require_admin
from ..timeutil import as_utc, iso, parse_iso
from .student import booking_view

router = APIRouter(prefix="/api/admin", tags=["admin"])
auth = APIRouter(dependencies=[Depends(require_admin)])


@router.post("/login")
def login(body: LoginIn):
    rate_check("admin:" + body.username)
    if not check_login(body.username, body.password):
        rate_fail("admin:" + body.username)
        raise HTTPException(401, "Wrong username or password")
    rate_reset("admin:" + body.username)
    return {"token": create_token(body.username)}


# ---------- dashboard ----------
@auth.get("/stats")
def stats(db: Session = Depends(get_db)):
    count = lambda m, *w: db.exec(select(func.count()).select_from(m).where(*w)).one()  # noqa: E731
    return {"subjects": count(Subject), "questions": count(Question, Question.is_active == True),  # noqa: E712
            "sessions": count(InterviewSession), "active_sessions": count(InterviewSession, InterviewSession.status == "active"),
            "completed_sessions": count(InterviewSession, InterviewSession.status == "completed"),
            "submissions": count(Submission), "open_invites": count(Invite, Invite.used == False),  # noqa: E712
            "courses": count(Course, Course.is_active == True), "students": count(Student), "exams_taken": count(ExamResult),  # noqa: E712
            "upcoming_bookings": count(Booking, Booking.status == "booked"),
            "scheduled_interviews": count(ScheduledInterview, ScheduledInterview.status.in_(["scheduled", "live"]))}


# ---------- subjects ----------
# ---------- courses ----------
@auth.get("/courses")
def list_courses(db: Session = Depends(get_db)):
    return services.course_summaries(db, include_inactive=True)


@auth.post("/courses")
def create_course(body: CourseIn, db: Session = Depends(get_db)):
    if db.exec(select(Course).where(Course.name == body.name)).first():
        raise HTTPException(400, "A course with this name already exists")
    c = Course(**body.model_dump())
    db.add(c); db.commit(); db.refresh(c)
    return c


@auth.put("/courses/{cid}")
def update_course(cid: int, body: CourseIn, db: Session = Depends(get_db)):
    c = db.get(Course, cid)
    if not c:
        raise HTTPException(404, "Course not found")
    if db.exec(select(Course).where(Course.name == body.name, Course.id != cid)).first():
        raise HTTPException(400, "A course with this name already exists")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    db.add(c); db.commit(); db.refresh(c)
    return c


@auth.delete("/courses/{cid}")
def delete_course(cid: int, db: Session = Depends(get_db)):
    c = db.get(Course, cid)
    if not c:
        raise HTTPException(404, "Course not found")
    if db.exec(select(func.count()).select_from(Subject).where(Subject.course_id == cid)).one():
        raise HTTPException(400, "This course still has subjects. Move or delete them first, or deactivate the course.")
    db.delete(c); db.commit()
    return {"ok": True}


@auth.get("/subjects")
def list_subjects(db: Session = Depends(get_db)):
    qn = dict(db.exec(select(Question.subject_id, func.count()).group_by(Question.subject_id)).all())
    return [{**s.model_dump(), "question_count": qn.get(s.id, 0)} for s in db.exec(select(Subject).order_by(Subject.id)).all()]


@auth.post("/subjects")
def create_subject(body: SubjectIn, db: Session = Depends(get_db)):
    if db.exec(select(Subject).where(Subject.name == body.name)).first():
        raise HTTPException(400, "A subject with this name already exists")
    if body.course_id and not db.get(Course, body.course_id):
        raise HTTPException(400, "Unknown course")
    s = Subject(**body.model_dump())
    db.add(s); db.commit(); db.refresh(s)
    return s


@auth.put("/subjects/{sid}")
def update_subject(sid: int, body: SubjectIn, db: Session = Depends(get_db)):
    s = db.get(Subject, sid)
    if not s:
        raise HTTPException(404, "Subject not found")
    clash = db.exec(select(Subject).where(Subject.name == body.name, Subject.id != sid)).first()
    if clash:
        raise HTTPException(400, "A subject with this name already exists")
    if body.course_id and not db.get(Course, body.course_id):
        raise HTTPException(400, "Unknown course")
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.add(s); db.commit(); db.refresh(s)
    return s


@auth.delete("/subjects/{sid}")
def delete_subject(sid: int, db: Session = Depends(get_db)):
    s = db.get(Subject, sid)
    if not s:
        raise HTTPException(404, "Subject not found")
    if db.exec(select(func.count()).select_from(Question).where(Question.subject_id == sid)).one():
        raise HTTPException(400, "This subject still has questions. Deactivate it instead, or delete its questions first.")
    db.delete(s); db.commit()
    return {"ok": True}


# ---------- questions ----------
def _apply(q: Question, body: QuestionIn) -> None:
    data = body.model_dump()
    data["test_cases"] = [t for t in data["test_cases"]]
    for k, v in data.items():
        setattr(q, k, v)


@auth.get("/questions")
def list_questions(db: Session = Depends(get_db)):
    return db.exec(select(Question).order_by(Question.subject_id, Question.difficulty)).all()


@auth.post("/questions")
def create_question(body: QuestionIn, db: Session = Depends(get_db)):
    if not db.get(Subject, body.subject_id):
        raise HTTPException(400, "Unknown subject")
    q = Question(subject_id=body.subject_id, title=body.title, prompt=body.prompt, function_name=body.function_name)
    _apply(q, body)
    db.add(q); db.commit(); db.refresh(q)
    return q


@auth.put("/questions/{qid}")
def update_question(qid: int, body: QuestionIn, db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if not q:
        raise HTTPException(404, "Question not found")
    if not db.get(Subject, body.subject_id):
        raise HTTPException(400, "Unknown subject")
    _apply(q, body)
    q.version += 1
    db.add(q); db.commit(); db.refresh(q)
    return q


@auth.delete("/questions/{qid}")
def delete_question(qid: int, db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if not q:
        raise HTTPException(404, "Question not found")
    if db.exec(select(func.count()).select_from(Submission).where(Submission.question_id == qid)).one():
        q.is_active = False  # keep history intact for replay and calibration
        db.add(q); db.commit()
        return {"ok": True, "deactivated": True}
    db.delete(q); db.commit()
    return {"ok": True, "deactivated": False}


@auth.post("/questions/{qid}/validate")
def validate_question(qid: int, db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if not q:
        raise HTTPException(404, "Question not found")
    if not q.reference_solution.strip():
        raise HTTPException(400, "Add a reference solution first")
    qd = services.q_dict(q)
    res = sandbox.run_tests(q.reference_solution, qd, "T0")
    rows = [{"index": i, "passed": r["passed"], "error": r.get("error"), "got": r.get("got"), "runtime_ms": r.get("runtime_ms")}
            for i, r in enumerate(res["tests"])]
    return {"all_passed": bool(rows) and all(r["passed"] for r in rows), "fatal": res.get("fatal"), "tests": rows}


# ---------- invites ----------
@auth.get("/invites")
def list_invites(db: Session = Depends(get_db)):
    return db.exec(select(Invite).order_by(Invite.id.desc())).all()


@auth.post("/invites")
def create_invite(body: InviteIn, db: Session = Depends(get_db)):
    inv = Invite(code=secrets.token_hex(4).upper(), **body.model_dump())
    db.add(inv); db.commit(); db.refresh(inv)
    return inv


@auth.delete("/invites/{iid}")
def delete_invite(iid: int, db: Session = Depends(get_db)):
    inv = db.get(Invite, iid)
    if not inv:
        raise HTTPException(404, "Invite not found")
    db.delete(inv); db.commit()
    return {"ok": True}


# ---------- settings ----------
@auth.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return services.get_settings(db)


@auth.put("/settings")
def put_settings(body: Dict[str, Any], admin_user: str = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        res = services.set_settings(db, body)
        services.log_audit(db, "admin", admin_user, "update_settings", "settings", {"keys": sorted(body.keys())})
        return res
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------- sessions, live view, verification ----------
@auth.get("/sessions")
def list_sessions(db: Session = Depends(get_db)):
    rows = db.exec(select(InterviewSession).order_by(InterviewSession.started_at.desc())).all()
    counts = dict(db.exec(select(Submission.session_id, func.count()).group_by(Submission.session_id)).all())
    courses = {c.id: c.name for c in db.exec(select(Course)).all()}
    return [{"id": s.id, "candidate_name": s.candidate_name, "candidate_email": s.candidate_email, "status": s.status,
             "invite_code": s.invite_code, "started_at": iso(s.started_at), "ended_at": iso(s.ended_at), "answered": counts.get(s.id, 0),
             "n_max": s.n_max, "course": courses.get(s.course_id, ""), "student_id": s.student_id,
             "is_live_proctored": bool(s.is_live_proctored), "interviewer_name": s.interviewer_name or ""} for s in rows]


@auth.get("/sessions/{sid}")
def session_detail(sid: str, db: Session = Depends(get_db)):
    s = db.get(InterviewSession, sid)
    if not s:
        raise HTTPException(404, "Session not found")
    names = services.subject_names(db)
    titles = {q.id: q.title for q in db.exec(select(Question)).all()}
    subs = db.exec(select(Submission).where(Submission.session_id == sid).order_by(Submission.id)).all()
    traj = db.exec(select(BeliefState).where(BeliefState.session_id == sid).order_by(BeliefState.id)).all()
    events = db.exec(select(LedgerEvent).where(LedgerEvent.session_id == sid).order_by(LedgerEvent.seq)).all()
    chat = db.exec(select(ChatMessage).where(ChatMessage.room_id == f"session:{sid}").order_by(ChatMessage.id.asc())).all()
    cur_q = db.get(Question, s.current_question_id) if s.current_question_id else None
    room_id = f"session:{sid}"
    cached = realtime.hub.get_code(room_id)
    live_code = cached or {
        "question_id": s.live_question_id or s.current_question_id,
        "code": s.live_code if s.live_code else (cur_q.starter_code if cur_q else ""),
        "cursor_line": s.live_cursor_line or 1,
        "cursor_col": s.live_cursor_col or 1,
        "updated_at": iso(s.live_updated_at) if s.live_updated_at else iso(s.started_at),
    }
    return {"session": {"id": s.id, "candidate_name": s.candidate_name, "candidate_email": s.candidate_email, "status": s.status,
                        "started_at": iso(s.started_at), "ended_at": iso(s.ended_at), "n_max": s.n_max, "weights": s.weights,
                        "bank_hash": s.bank_hash, "head_hash": s.head_hash, "signature": s.signature,
                        "is_live_proctored": bool(s.is_live_proctored), "interviewer_name": s.interviewer_name or ""},
            "current_question": {"id": cur_q.id, "title": cur_q.title, "subject": names.get(cur_q.subject_id, ""),
                                 "prompt": cur_q.prompt, "function_name": cur_q.function_name,
                                 "starter_code": cur_q.starter_code} if cur_q else None,
            "live_code": live_code,
            "last_run": realtime.hub.get_run(room_id),
            "chat": [{"id": m.id, "sender_role": m.sender_role, "sender_name": m.sender_name, "text": m.text,
                      "created_at": iso(m.created_at)} for m in chat],
            "beliefs": services.beliefs_view(db, s),
            "submissions": [{"id": x.id, "question": titles.get(x.question_id, ""), "subject": names.get(x.subject_id, ""),
                             "verdict": x.verdict, "r": x.graded_response, "omega": x.omega, "code": x.code,
                             "faults": x.feature_vector.get("faults", []), "T": x.feature_vector.get("T"),
                             "A": x.feature_vector.get("A"), "E": x.feature_vector.get("E"),
                             "tier": x.feature_vector.get("tier"), "telemetry": x.behavioral_signals,
                             "ml_code": x.feature_vector.get("ml_code"),
                             "ml_integrity": (x.behavioral_signals or {}).get("ml_integrity"),
                             "created_at": iso(x.created_at)} for x in subs],
            "trajectory": [{"step": i + 1, "subject": names.get(b.subject_id, ""), "mu": b.mu, "sigma": b.sigma} for i, b in enumerate(traj)],
            "events": [{"seq": e.seq, "type": e.type, "hash": e.hash, "payload": e.payload} for e in events]}


@auth.post("/sessions/{sid}/verify")
def verify(sid: str, db: Session = Depends(get_db)):
    s = db.get(InterviewSession, sid)
    if not s:
        raise HTTPException(404, "Session not found")
    return ledger.verify_session(db, s)


# ---------- calibration (drift between assigned and observed difficulty) ----------
@auth.get("/calibration")
def calibration(db: Session = Depends(get_db)):
    s = services.get_settings(db)
    rows = db.exec(select(Submission)).all()
    by_q: Dict[int, list] = {}
    for r in rows:
        d = r.feature_vector.get("delta")
        if d is not None:
            by_q.setdefault(r.question_id, []).append(d)
    out = []
    for q in db.exec(select(Question)).all():
        ds = by_q.get(q.id, [])
        n = len(ds)
        mean = sum(ds) / n if n else 0.0
        sd = math.sqrt(sum((x - mean) ** 2 for x in ds) / (n - 1)) if n > 1 else 0.0
        z = mean / (sd / math.sqrt(n)) if n > 1 and sd > 0 else 0.0
        sug = max(-4.0, min(4.0, q.difficulty - float(s["calibration_gamma"]) * mean)) if n >= int(s["calibration_min_n"]) else None
        out.append({"question_id": q.id, "title": q.title, "difficulty": q.difficulty, "n": n, "mean_residual": round(mean, 4),
                    "z": round(z, 2), "flag": bool(n >= int(s["calibration_min_n"]) and abs(z) > 2),
                    "suggested_difficulty": round(sug, 3) if sug is not None else None})
    return out


# ---------- export / import ----------
@auth.get("/export")
def export(db: Session = Depends(get_db)):
    names = services.subject_names(db)
    qs = []
    for q in db.exec(select(Question)).all():
        d = q.model_dump(exclude={"id", "version", "updated_at", "subject_id", "secondary"})
        d["subject"] = names[q.subject_id]
        d["secondary"] = [{"subject": names.get(int(x["subject_id"]), ""), "lambda": x.get("lambda", 0.3)} for x in (q.secondary or [])]
        qs.append(d)
    cnames = {c.id: c.name for c in db.exec(select(Course)).all()}
    return {"courses": [c.model_dump(exclude={"id", "created_at"}) for c in db.exec(select(Course)).all()],
            "subjects": [{**s.model_dump(exclude={"id", "course_id"}), "course": cnames.get(s.course_id)} for s in db.exec(select(Subject)).all()],
            "questions": qs, "settings": services.get_settings(db)}


@auth.post("/import")
def import_data(body: ImportIn, db: Session = Depends(get_db)):
    courses = {c.name: c for c in db.exec(select(Course)).all()}
    for cd in body.courses:
        c = courses.get(cd.get("name"))
        if not c:
            c = Course(name=cd["name"]); db.add(c)
        c.description, c.icon, c.is_active = cd.get("description", ""), cd.get("icon", "📘"), bool(cd.get("is_active", True))
        db.flush(); courses[c.name] = c
    ids = {s.name: s for s in db.exec(select(Subject)).all()}
    for sd in body.subjects:
        s = ids.get(sd.get("name"))
        if not s:
            s = Subject(name=sd["name"]); db.add(s)
        s.description, s.weight, s.is_active = sd.get("description", ""), float(sd.get("weight", 1.0)), bool(sd.get("is_active", True))
        if sd.get("course") in courses:
            s.course_id = courses[sd["course"]].id
        db.flush(); ids[s.name] = s
    created = updated = 0
    for qd in body.questions:
        subj = ids.get(qd.get("subject"))
        if not subj:
            raise HTTPException(400, f"Unknown subject '{qd.get('subject')}' for question '{qd.get('title')}'")
        sec = [{"subject_id": ids[x["subject"]].id, "lambda": x.get("lambda", 0.3)} for x in qd.get("secondary", []) if x.get("subject") in ids]
        payload = {k: v for k, v in qd.items() if k not in ("subject", "secondary")}
        QuestionIn(subject_id=subj.id, secondary=sec, **payload)  # validates
        q = db.exec(select(Question).where(Question.subject_id == subj.id, Question.title == qd["title"])).first()
        if q:
            for k, v in payload.items():
                setattr(q, k, v)
            q.secondary, q.version = sec, q.version + 1
            updated += 1
        else:
            q = Question(subject_id=subj.id, secondary=sec, **payload); created += 1
        db.add(q)
    if body.settings:
        db.commit()
        services.set_settings(db, {k: v for k, v in body.settings.items() if k in services.DEFAULTS})
    db.commit()
    return {"created": created, "updated": updated}

# ---------- mentors, availability slots and bookings ----------
@auth.get("/mentors")
def list_mentors(db: Session = Depends(get_db)):
    names = {c.id: c.name for c in db.exec(select(Course)).all()}
    out = []
    for m in db.exec(select(Mentor).order_by(Mentor.name)).all():
        total = db.exec(select(func.count()).select_from(MentorSlot).where(MentorSlot.mentor_id == m.id, MentorSlot.start_at > now())).one()
        booked = db.exec(select(func.count()).select_from(MentorSlot).where(MentorSlot.mentor_id == m.id, MentorSlot.start_at > now(),
                                                                           MentorSlot.booked == True)).one()  # noqa: E712
        out.append({**m.model_dump(exclude={"password_hash"}), "courses": [names.get(c, "") for c in m.course_ids],
                    "upcoming_slots": total, "upcoming_booked": booked, "has_login": bool(m.email and m.password_hash)})
    return out


@auth.post("/mentors")
def create_mentor(body: MentorIn, admin_user: str = Depends(require_admin), db: Session = Depends(get_db)):
    data = body.model_dump(exclude={"password"})
    pw = (body.password or "").strip() or "mentor123"
    m = Mentor(**data, password_hash=hash_password(pw))
    db.add(m); db.commit(); db.refresh(m)
    out = m.model_dump(exclude={"password_hash"})
    services.log_audit(db, "admin", admin_user, "create_mentor", str(out["id"]), {"name": out["name"], "email": out["email"]})
    return out


@auth.put("/mentors/{mid}")
def update_mentor(mid: int, body: MentorIn, admin_user: str = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(Mentor, mid)
    if not m:
        raise HTTPException(404, "Mentor not found")
    for k, v in body.model_dump(exclude={"password"}).items():
        setattr(m, k, v)
    if (body.password or "").strip():
        m.password_hash = hash_password(body.password.strip())
    db.add(m); db.commit(); db.refresh(m)
    out = m.model_dump(exclude={"password_hash"})
    services.log_audit(db, "admin", admin_user, "update_mentor", str(out["id"]), {"name": out["name"], "email": out["email"]})
    return out


@auth.delete("/mentors/{mid}")
def delete_mentor(mid: int, db: Session = Depends(get_db)):
    m = db.get(Mentor, mid)
    if not m:
        raise HTTPException(404, "Mentor not found")
    if db.exec(select(func.count()).select_from(Booking).where(Booking.mentor_id == mid)).one():
        m.is_active = False  # keep booking history
        db.add(m); db.commit()
        return {"ok": True, "deactivated": True}
    for sl in db.exec(select(MentorSlot).where(MentorSlot.mentor_id == mid)).all():
        db.delete(sl)
    db.delete(m); db.commit()
    return {"ok": True, "deactivated": False}


@auth.get("/mentors/{mid}/slots")
def mentor_slots(mid: int, db: Session = Depends(get_db)):
    rows = db.exec(select(MentorSlot).where(MentorSlot.mentor_id == mid, MentorSlot.start_at > now() - timedelta(days=1))
                   .order_by(MentorSlot.start_at).limit(500)).all()
    out = []
    for s in rows:
        who = None
        if s.booked:
            b = db.exec(select(Booking).where(Booking.slot_id == s.id, Booking.status != "cancelled")).first()
            st = db.get(Student, b.student_id) if b else None
            who = st.name if st else None
        out.append({"id": s.id, "start_at": iso(s.start_at), "duration_min": s.duration_min, "booked": s.booked, "student": who})
    return out


@auth.post("/mentors/{mid}/slots/batch")
def add_slots(mid: int, body: SlotsBatchIn, db: Session = Depends(get_db)):
    if not db.get(Mentor, mid):
        raise HTTPException(404, "Mentor not found")
    existing = {as_utc(s.start_at) for s in db.exec(select(MentorSlot).where(MentorSlot.mentor_id == mid)).all()}
    created = skipped = 0
    for raw in body.starts:
        try:
            start = parse_iso(raw)
        except ValueError:
            raise HTTPException(400, f"Invalid time: {raw}")
        if start <= now() or start in existing:
            skipped += 1
            continue
        db.add(MentorSlot(mentor_id=mid, start_at=start, duration_min=body.duration_min))
        existing.add(start)
        created += 1
    db.commit()
    return {"created": created, "skipped": skipped}


@auth.delete("/slots/{sid}")
def delete_slot(sid: int, db: Session = Depends(get_db)):
    sl = db.get(MentorSlot, sid)
    if not sl:
        raise HTTPException(404, "Slot not found")
    if sl.booked:
        raise HTTPException(400, "This slot is booked. Cancel the booking first.")
    db.delete(sl); db.commit()
    return {"ok": True}


@auth.get("/bookings")
def list_bookings(status: Optional[str] = None, db: Session = Depends(get_db)):
    q = select(Booking)
    if status:
        q = q.where(Booking.status == status)
    out = []
    for b in db.exec(q).all():
        v = booking_view(db, b)
        st = db.get(Student, b.student_id)
        out.append({**v, "student_name": st.name if st else "", "student_email": st.email if st else ""})
    return sorted(out, key=lambda v: v["start_at"], reverse=True)


@auth.put("/bookings/{bid}")
def update_booking(bid: int, body: BookingUpdate, db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b:
        raise HTTPException(404, "Booking not found")
    if body.status not in ("booked", "cancelled", "completed"):
        raise HTTPException(400, "Status must be booked, cancelled or completed")
    slot = db.get(MentorSlot, b.slot_id)
    if body.status == "cancelled" and b.status != "cancelled":
        slot.booked, b.cancelled_at = False, now()
    elif body.status != "cancelled" and b.status == "cancelled":
        if slot.booked:
            raise HTTPException(409, "That slot has since been booked by someone else")
        slot.booked, b.cancelled_at = True, None
    b.status = body.status
    db.add(slot); db.add(b); db.commit()
    return booking_view(db, b)


# ---------- students, exam records and reports ----------
def _result_row(r: ExamResult) -> Dict[str, Any]:
    d = r.model_dump(exclude={"completed_at"})
    d["completed_at"] = iso(r.completed_at)
    d["percent_marks"] = round(100 * r.marks_obtained / r.marks_total, 1) if r.marks_total else 0.0
    return d


def _results(db: Session, course_id: Optional[int]) -> List[ExamResult]:
    q = select(ExamResult).order_by(ExamResult.completed_at.desc())
    if course_id:
        q = q.where(ExamResult.course_id == course_id)
    return db.exec(q).all()


@auth.get("/students")
def list_students(db: Session = Depends(get_db)):
    out = []
    for st in db.exec(select(Student).order_by(Student.created_at.desc())).all():
        res = db.exec(select(ExamResult).where(ExamResult.student_id == st.id).order_by(ExamResult.completed_at.desc())).all()
        nb = db.exec(select(func.count()).select_from(Booking).where(Booking.student_id == st.id, Booking.status != "cancelled")).one()
        out.append({"id": st.id, "name": st.name, "email": st.email, "joined": iso(st.created_at), "exams": len(res),
                    "best_score": max((r.score for r in res), default=None), "last_score": res[0].score if res else None,
                    "last_exam": iso(res[0].completed_at) if res else None, "bookings": nb, "is_active": st.is_active})
    return out


@auth.get("/results")
def list_results(course_id: Optional[int] = None, db: Session = Depends(get_db)):
    return [_result_row(r) for r in _results(db, course_id)]


@auth.get("/reports/summary")
def report_summary(course_id: Optional[int] = None, db: Session = Depends(get_db)):
    s = services.get_settings(db)
    rows = _results(db, course_id)
    pass_mark = float(s["pass_mark"])
    scores = [r.score for r in rows]
    ident = lambda r: ("s", r.student_id) if r.student_id else ("g", (r.student_email or r.student_name).lower())  # noqa: E731
    by_course: Dict[str, List[float]] = {}
    by_subject: Dict[str, List[float]] = {}
    for r in rows:
        by_course.setdefault(r.course_name or "—", []).append(r.score)
        for ps in r.per_subject:
            if ps.get("n"):
                by_subject.setdefault(ps["subject"], []).append(ps["pct"])
    taken_ids = {r.student_id for r in db.exec(select(ExamResult)).all() if r.student_id}
    not_taken = [{"id": st.id, "name": st.name, "email": st.email} for st in db.exec(select(Student)).all() if st.id not in taken_ids]
    best = sorted(rows, key=lambda r: -r.score)
    return {
        "pass_mark": pass_mark, "exams": len(rows), "students_examined": len({ident(r) for r in rows}),
        "students_registered": db.exec(select(func.count()).select_from(Student)).one(),
        "avg_score": round(statistics.mean(scores), 1) if scores else 0, "median_score": round(statistics.median(scores), 1) if scores else 0,
        "pass_rate": round(100 * sum(1 for x in scores if x >= pass_mark) / len(scores), 1) if scores else 0,
        "grades": {g: sum(1 for r in rows if r.grade == g) for g in "ABCDF"},
        "by_course": [{"course": k, "exams": len(v), "avg": round(statistics.mean(v), 1),
                       "pass_rate": round(100 * sum(1 for x in v if x >= pass_mark) / len(v), 1)} for k, v in by_course.items()],
        "by_subject": [{"subject": k, "avg": round(statistics.mean(v), 1), "n": len(v)} for k, v in sorted(by_subject.items())],
        "top": [{"name": r.student_name, "course": r.course_name, "score": r.score} for r in best[:5]],
        "bottom": [{"name": r.student_name, "course": r.course_name, "score": r.score} for r in best[::-1][:5]],
        "not_taken": not_taken,
    }


@auth.get("/results.csv")
def results_csv(course_id: Optional[int] = None, db: Session = Depends(get_db)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Student", "Email", "Course", "Score (0-100)", "Ability estimate (0-100)", "Grade", "Marks obtained", "Marks total", "Marks %", "Questions answered",
                "Avg tests passed %", "Duration (min)", "Subject scores", "Completed at (UTC)"])
    for r in _results(db, course_id):
        subj = "; ".join(f"{p['subject']}: {p['pct']}%" for p in r.per_subject if p.get("n"))
        w.writerow([r.student_name, r.student_email, r.course_name, r.score, r.ability_score, r.grade, r.marks_obtained, r.marks_total,
                    round(100 * r.marks_obtained / r.marks_total, 1) if r.marks_total else 0, r.questions_answered, r.avg_tests_passed,
                    round(r.duration_s / 60, 1), subj, iso(r.completed_at)])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="exam-results.csv"'})


router.include_router(auth)
