"""Real-time interview rooms (WebSockets for live code, chat, WebRTC signaling) and live interview scheduling."""
import secrets
import time
from datetime import timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlmodel import Session, or_, select

from .. import realtime, services
from ..db import engine, get_db
from ..models import (Booking, ChatMessage, Course, InterviewSession, Mentor, MentorSlot, PeerRoom, Question,
                      ScheduledInterview, Student, now)
from ..schemas import ChatMessageIn, CodeSnapshotIn, ScheduledInterviewIn, ScheduledInterviewUpdate
from ..security import decode_token, optional_student, require_admin, require_student
from ..timeutil import as_utc, iso, parse_iso
from .candidate import _auth as candidate_session_auth
from .student import booking_view

router = APIRouter(tags=["live"])


def _chat_dict(m: ChatMessage) -> Dict[str, Any]:
    return {
        "id": m.id,
        "room_id": m.room_id,
        "sender_role": m.sender_role,
        "sender_name": m.sender_name,
        "text": m.text,
        "created_at": iso(m.created_at),
    }


def _load_chat(db: Session, room_id: str, limit: int = 200) -> List[Dict[str, Any]]:
    rows = db.exec(
        select(ChatMessage).where(ChatMessage.room_id == room_id).order_by(ChatMessage.id.asc()).limit(limit)
    ).all()
    return [_chat_dict(r) for r in rows]


def _save_chat(db: Session, room_id: str, role: str, name: str, text: str) -> Dict[str, Any]:
    clean = text.strip()
    if not clean:
        raise HTTPException(400, "Message cannot be empty")
    m = ChatMessage(room_id=room_id, sender_role=role, sender_name=name, text=clean[:2000])
    db.add(m)
    db.commit()
    db.refresh(m)
    return _chat_dict(m)


def _session_live_code(db: Session, sess: InterviewSession) -> Dict[str, Any]:
    room_id = f"session:{sess.id}"
    cached = realtime.hub.get_code(room_id)
    q = db.get(Question, sess.current_question_id) if sess.current_question_id else None
    q_info = None
    if q:
        names = services.subject_names(db)
        q_info = {
            "id": q.id,
            "title": q.title,
            "subject": names.get(q.subject_id, ""),
            "prompt": q.prompt,
            "function_name": q.function_name,
            "starter_code": q.starter_code,
        }
    if cached:
        code_data = {**cached}
    else:
        code_data = {
            "question_id": sess.live_question_id or sess.current_question_id,
            "code": sess.live_code if sess.live_code else (q.starter_code if q else ""),
            "cursor_line": sess.live_cursor_line or 1,
            "cursor_col": sess.live_cursor_col or 1,
            "updated_at": iso(sess.live_updated_at) if sess.live_updated_at else iso(sess.started_at),
        }
    return {
        **code_data,
        "question": q_info,
        "last_run": realtime.hub.get_run(room_id),
    }


def _scheduled_view(db: Session, si: ScheduledInterview) -> Dict[str, Any]:
    course = db.get(Course, si.course_id)
    mentor = db.get(Mentor, si.mentor_id) if si.mentor_id else None
    start = as_utc(si.scheduled_at)
    end = start + timedelta(minutes=si.duration_min)
    cur = now()
    can_join = si.status == "live" or (si.status == "scheduled" and cur >= start - timedelta(minutes=10) and cur <= end + timedelta(minutes=30))
    return {
        "id": si.id,
        "join_code": si.join_code,
        "student_id": si.student_id,
        "candidate_name": si.candidate_name,
        "candidate_email": si.candidate_email,
        "mentor_id": si.mentor_id,
        "interviewer_name": si.interviewer_name or (mentor.name if mentor else "Interviewer"),
        "course_id": si.course_id,
        "course": course.name if course else "",
        "scheduled_at": iso(start),
        "end_at": iso(end),
        "duration_min": si.duration_min,
        "max_questions": si.max_questions,
        "notes": si.notes,
        "status": si.status,
        "session_id": si.session_id,
        "can_join_now": can_join,
        "created_at": iso(si.created_at),
    }


def _ensure_scheduled_session(db: Session, si: ScheduledInterview) -> InterviewSession:
    if si.status == "cancelled":
        raise HTTPException(400, "This scheduled interview has been cancelled.")
    if si.session_id:
        existing = db.get(InterviewSession, si.session_id)
        if existing:
            return existing
    st = db.get(Student, si.student_id) if si.student_id else None
    mentor = db.get(Mentor, si.mentor_id) if si.mentor_id else None
    interviewer = si.interviewer_name or (mentor.name if mentor else "Interviewer")
    try:
        sess = services.start_session(
            db,
            name=si.candidate_name,
            email=si.candidate_email,
            invite_code=None,
            course_id=si.course_id,
            student=st,
            n_max_override=si.max_questions,
            is_live_proctored=True,
            scheduled_interview_id=si.id,
            interviewer_name=interviewer,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    si.session_id = sess.id
    if si.status == "scheduled":
        si.status = "live"
    db.add(si)
    db.commit()
    db.refresh(si)
    return sess


def _ensure_booking_session(db: Session, b: Booking) -> InterviewSession:
    if b.status == "cancelled":
        raise HTTPException(400, "This booking has been cancelled.")
    if b.interview_session_id:
        existing = db.get(InterviewSession, b.interview_session_id)
        if existing:
            return existing
    st = db.get(Student, b.student_id)
    mentor = db.get(Mentor, b.mentor_id)
    cid = b.course_id
    if not cid and mentor and mentor.course_ids:
        cid = mentor.course_ids[0]
    try:
        sess = services.start_session(
            db,
            name=st.name if st else "Student",
            email=st.email if st else "",
            invite_code=None,
            course_id=cid,
            student=st,
            is_live_proctored=True,
            interviewer_name=mentor.name if mentor else "Mentor",
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    b.interview_session_id = sess.id
    db.add(b)
    db.commit()
    db.refresh(b)
    return sess


# ==============================================================================
# WebSocket Rooms (Live Code + Chat + Presence + WebRTC Signaling)
# ==============================================================================
async def _run_room_ws(ws: WebSocket, room_id: str, role: str, display_name: str, session_id: Optional[str] = None) -> None:
    await ws.accept()
    peer_id = secrets.token_hex(8)
    peer = await realtime.hub.join(room_id, peer_id, role, display_name, ws)
    with Session(engine) as db:
        history = _load_chat(db, room_id)
        live_code = None
        if session_id:
            sess = db.get(InterviewSession, session_id)
            if sess:
                live_code = _session_live_code(db, sess)
    await ws.send_json({
        "type": "init",
        "peer_id": peer_id,
        "role": role,
        "name": display_name,
        "participants": realtime.hub.participants(room_id),
        "chat": history,
        "live_code": live_code,
        "whiteboard": realtime.hub.get_whiteboard(room_id),
    })
    last_db_save = 0.0
    last_snap_save = 0.0
    try:
        while True:
            msg = await ws.receive_json()
            mtype = msg.get("type")
            if mtype == "ping":
                await ws.send_json({"type": "pong"})

            elif mtype == "code_update" and session_id and role == "candidate":
                code_str = str(msg.get("code", ""))[:50_000]
                qid = msg.get("question_id")
                line = msg.get("cursor_line")
                col = msg.get("cursor_col")
                snap = realtime.hub.update_code(room_id, {
                    "question_id": qid,
                    "code": code_str,
                    "cursor_line": line,
                    "cursor_col": col,
                    "updated_at": iso(now()),
                })
                await realtime.hub.broadcast(
                    room_id,
                    {"type": "code_update", **snap, "from": peer_id},
                    exclude_peer_id=peer_id,
                )
                ts = time.monotonic()
                if ts - last_db_save >= 1.5 or msg.get("persist"):
                    last_db_save = ts
                    with Session(engine) as db:
                        sess = db.get(InterviewSession, session_id)
                        if sess:
                            sess.live_code = code_str
                            if qid is not None:
                                sess.live_question_id = int(qid)
                            sess.live_cursor_line = int(line) if line is not None else None
                            sess.live_cursor_col = int(col) if col is not None else None
                            sess.live_updated_at = now()
                            db.add(sess)
                            db.commit()
                            if ts - last_snap_save >= 4.0 or msg.get("persist"):
                                last_snap_save = ts
                                services.record_snapshot(db, sess, sess.live_question_id, code_str, event_type="edit")

            elif mtype == "whiteboard_op":
                op = msg.get("op")
                if isinstance(op, dict):
                    saved_op = realtime.hub.add_whiteboard_op(room_id, {**op, "by": display_name})
                    await realtime.hub.broadcast(
                        room_id,
                        {"type": "whiteboard_op", "op": saved_op, "from": peer_id},
                        exclude_peer_id=peer_id,
                    )

            elif mtype == "whiteboard_undo":
                ops = realtime.hub.undo_whiteboard_op(room_id)
                await realtime.hub.broadcast(room_id, {"type": "whiteboard_sync", "ops": ops})

            elif mtype == "whiteboard_clear":
                realtime.hub.clear_whiteboard(room_id)
                await realtime.hub.broadcast(room_id, {"type": "whiteboard_sync", "ops": []})

            elif mtype == "chat_message":
                text = str(msg.get("text", "")).strip()
                if text:
                    with Session(engine) as db:
                        saved = _save_chat(db, room_id, role, display_name, text)
                    await realtime.hub.broadcast(room_id, {"type": "chat_message", "message": saved})

            elif mtype == "call_join":
                peer.in_call = True
                ms = msg.get("media_state") or {}
                peer.media_state = {
                    "audio": bool(ms.get("audio", False)),
                    "video": bool(ms.get("video", False)),
                    "screen": bool(ms.get("screen", False)),
                }
                await realtime.hub.broadcast(
                    room_id,
                    {"type": "call_join", "from": peer_id, "role": role, "name": display_name, "media_state": peer.media_state},
                    exclude_peer_id=peer_id,
                )
                await realtime.hub.broadcast(room_id, {"type": "presence", "participants": realtime.hub.participants(room_id)})

            elif mtype == "call_leave":
                peer.in_call = False
                peer.media_state = {"audio": False, "video": False, "screen": False}
                await realtime.hub.broadcast(room_id, {"type": "call_leave", "from": peer_id}, exclude_peer_id=peer_id)
                await realtime.hub.broadcast(room_id, {"type": "presence", "participants": realtime.hub.participants(room_id)})

            elif mtype == "media_state":
                ms = msg.get("media_state") or {}
                peer.media_state = {
                    "audio": bool(ms.get("audio", False)),
                    "video": bool(ms.get("video", False)),
                    "screen": bool(ms.get("screen", False)),
                }
                await realtime.hub.broadcast(
                    room_id,
                    {"type": "media_state", "from": peer_id, "media_state": peer.media_state},
                    exclude_peer_id=peer_id,
                )
                await realtime.hub.broadcast(room_id, {"type": "presence", "participants": realtime.hub.participants(room_id)})

            elif mtype in ("rtc_offer", "rtc_answer", "rtc_ice"):
                payload = {
                    "type": mtype,
                    "from": peer_id,
                    "role": role,
                    "name": display_name,
                    "data": msg.get("data"),
                }
                target = msg.get("to")
                if target:
                    await realtime.hub.send_to(room_id, str(target), payload)
                else:
                    await realtime.hub.broadcast(room_id, payload, exclude_peer_id=peer_id)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        # Flush latest live code to DB when candidate disconnects
        if session_id and role == "candidate":
            cached = realtime.hub.get_code(room_id)
            if cached:
                with Session(engine) as db:
                    sess = db.get(InterviewSession, session_id)
                    if sess:
                        sess.live_code = cached.get("code", "")
                        if cached.get("question_id") is not None:
                            sess.live_question_id = int(cached["question_id"])
                        sess.live_cursor_line = cached.get("cursor_line")
                        sess.live_cursor_col = cached.get("cursor_col")
                        sess.live_updated_at = now()
                        db.add(sess)
                        db.commit()
        await realtime.hub.leave(room_id, peer_id)


@router.websocket("/api/ws/sessions/{session_id}")
async def ws_session(
    ws: WebSocket,
    session_id: str,
    token: str = Query(default=""),
    student_token: str = Query(default=""),
    admin_token: str = Query(default=""),
    mentor_token: str = Query(default=""),
    name: str = Query(default=""),
):
    with Session(engine) as db:
        sess = db.get(InterviewSession, session_id)
        if not sess:
            await ws.close(code=4404)
            return
        role: Optional[str] = None
        display_name = ""
        adm = decode_token(admin_token)
        mtr = decode_token(mentor_token)
        if adm and adm.get("role", "admin") == "admin":
            role = "interviewer"
            display_name = name.strip() or sess.interviewer_name or "Interviewer"
        elif mtr and mtr.get("role") == "mentor":
            m_obj = db.get(Mentor, int(mtr["sub"]))
            if m_obj and m_obj.is_active:
                role = "interviewer"
                display_name = name.strip() or m_obj.name
        else:
            st_data = decode_token(student_token)
            st_id = int(st_data["sub"]) if (st_data and st_data.get("role") == "student") else None
            # Check if this student is the host interviewer of a Peer Mock Room for this session
            peer_host = db.exec(
                select(PeerRoom).where(PeerRoom.interview_session_id == session_id, PeerRoom.host_student_id == st_id)
            ).first() if st_id else None
            if peer_host and st_id != sess.student_id:
                host_st = db.get(Student, st_id)
                role = "interviewer"
                display_name = (host_st.name if host_st else "Peer Interviewer") + " (Peer)"
            else:
                st_ok = bool(st_id and sess.student_id == st_id)
                if (token and token == sess.access_token) or st_ok:
                    role = "candidate"
                    display_name = sess.candidate_name or "Candidate"
        if not role:
            await ws.close(code=4401)
            return
    await _run_room_ws(ws, f"session:{session_id}", role, display_name, session_id=session_id)


@router.websocket("/api/ws/bookings/{booking_id}")
async def ws_booking(
    ws: WebSocket,
    booking_id: int,
    student_token: str = Query(default=""),
    admin_token: str = Query(default=""),
    mentor_token: str = Query(default=""),
    name: str = Query(default=""),
):
    with Session(engine) as db:
        b = db.get(Booking, booking_id)
        if not b or b.status == "cancelled":
            await ws.close(code=4404)
            return
        mentor = db.get(Mentor, b.mentor_id)
        student = db.get(Student, b.student_id)
        role: Optional[str] = None
        display_name = ""
        adm = decode_token(admin_token)
        mtr = decode_token(mentor_token)
        if adm and adm.get("role", "admin") == "admin":
            role = "interviewer"
            display_name = name.strip() or (mentor.name if mentor else "Mentor")
        elif mtr and mtr.get("role") == "mentor" and int(mtr["sub"]) == b.mentor_id:
            role = "interviewer"
            display_name = mentor.name if mentor else "Mentor"
        else:
            st_data = decode_token(student_token)
            if st_data and st_data.get("role") == "student" and int(st_data["sub"]) == b.student_id:
                role = "candidate"
                display_name = student.name if student else "Student"
        if not role:
            await ws.close(code=4401)
            return
    await _run_room_ws(ws, f"booking:{booking_id}", role, display_name, session_id=None)


# ==============================================================================
# Session Chat & Live Code REST endpoints
# ==============================================================================
@router.get("/api/sessions/{session_id}/chat")
def candidate_get_chat(sess: InterviewSession = Depends(candidate_session_auth), db: Session = Depends(get_db)):
    return _load_chat(db, f"session:{sess.id}")


@router.post("/api/sessions/{session_id}/chat")
def candidate_post_chat(body: ChatMessageIn, sess: InterviewSession = Depends(candidate_session_auth), db: Session = Depends(get_db)):
    room_id = f"session:{sess.id}"
    saved = _save_chat(db, room_id, "candidate", sess.candidate_name or "Candidate", body.text)
    realtime.hub.broadcast_sync(room_id, {"type": "chat_message", "message": saved})
    return saved


@router.post("/api/sessions/{session_id}/live-code")
def candidate_post_code(body: CodeSnapshotIn, sess: InterviewSession = Depends(candidate_session_auth), db: Session = Depends(get_db)):
    room_id = f"session:{sess.id}"
    qid = body.question_id or sess.current_question_id
    sess.live_code = body.code
    sess.live_question_id = qid
    sess.live_cursor_line = body.cursor_line
    sess.live_cursor_col = body.cursor_col
    sess.live_updated_at = now()
    db.add(sess)
    db.commit()
    services.record_snapshot(db, sess, qid, body.code, event_type="edit")
    snap = realtime.hub.update_code(room_id, {
        "question_id": qid,
        "code": body.code,
        "cursor_line": body.cursor_line,
        "cursor_col": body.cursor_col,
        "updated_at": iso(sess.live_updated_at),
    })
    realtime.hub.broadcast_sync(room_id, {"type": "code_update", **snap}, role_filter="interviewer")
    return snap


@router.get("/api/admin/sessions/{session_id}/chat")
def admin_get_chat(session_id: str, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    if not db.get(InterviewSession, session_id):
        raise HTTPException(404, "Session not found")
    return _load_chat(db, f"session:{session_id}")


@router.post("/api/admin/sessions/{session_id}/chat")
def admin_post_chat(session_id: str, body: ChatMessageIn, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    sess = db.get(InterviewSession, session_id)
    if not sess:
        raise HTTPException(404, "Session not found")
    room_id = f"session:{sess.id}"
    saved = _save_chat(db, room_id, "interviewer", sess.interviewer_name or "Interviewer", body.text)
    realtime.hub.broadcast_sync(room_id, {"type": "chat_message", "message": saved})
    return saved


@router.get("/api/admin/sessions/{session_id}/live-code")
def admin_get_live_code(session_id: str, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    sess = db.get(InterviewSession, session_id)
    if not sess:
        raise HTTPException(404, "Session not found")
    return {
        **_session_live_code(db, sess),
        "participants": realtime.hub.participants(f"session:{session_id}"),
    }


# ==============================================================================
# Booking In-App Room & Live Interview Launch endpoints
# ==============================================================================
@router.get("/api/student/bookings/{booking_id}")
def student_get_booking(booking_id: int, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b or b.student_id != st.id:
        raise HTTPException(404, "Booking not found")
    return booking_view(db, b)


@router.get("/api/student/bookings/{booking_id}/chat")
def student_booking_chat(booking_id: int, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b or b.student_id != st.id:
        raise HTTPException(404, "Booking not found")
    return _load_chat(db, f"booking:{booking_id}")


@router.post("/api/student/bookings/{booking_id}/chat")
def student_booking_post_chat(booking_id: int, body: ChatMessageIn, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b or b.student_id != st.id:
        raise HTTPException(404, "Booking not found")
    room_id = f"booking:{booking_id}"
    saved = _save_chat(db, room_id, "candidate", st.name, body.text)
    realtime.hub.broadcast_sync(room_id, {"type": "chat_message", "message": saved})
    return saved


@router.post("/api/student/bookings/{booking_id}/launch")
def student_launch_booking_interview(booking_id: int, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b or b.student_id != st.id:
        raise HTTPException(404, "Booking not found")
    if b.session_type != "live_interview":
        raise HTTPException(400, "This booking is a mentor chat, not a live coding interview.")
    if b.status == "cancelled":
        raise HTTPException(400, "This booking has been cancelled.")
    slot = db.get(MentorSlot, b.slot_id)
    start = as_utc(slot.start_at)
    # Allow joining if interviewer already started it, or within 10 minutes before start
    if not b.interview_session_id and now() < start - timedelta(minutes=10):
        raise HTTPException(400, "This live interview opens 10 minutes before the scheduled start time.")
    sess = _ensure_booking_session(db, b)
    return {"session_id": sess.id, "access_token": sess.access_token}


@router.get("/api/admin/bookings/{booking_id}")
def admin_get_booking(booking_id: int, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        raise HTTPException(404, "Booking not found")
    st = db.get(Student, b.student_id)
    return {**booking_view(db, b), "student_name": st.name if st else "", "student_email": st.email if st else ""}


@router.get("/api/admin/bookings/{booking_id}/chat")
def admin_booking_chat(booking_id: int, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    if not db.get(Booking, booking_id):
        raise HTTPException(404, "Booking not found")
    return _load_chat(db, f"booking:{booking_id}")


@router.post("/api/admin/bookings/{booking_id}/chat")
def admin_booking_post_chat(booking_id: int, body: ChatMessageIn, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        raise HTTPException(404, "Booking not found")
    mentor = db.get(Mentor, b.mentor_id)
    room_id = f"booking:{booking_id}"
    saved = _save_chat(db, room_id, "interviewer", mentor.name if mentor else "Mentor", body.text)
    realtime.hub.broadcast_sync(room_id, {"type": "chat_message", "message": saved})
    return saved


@router.post("/api/admin/bookings/{booking_id}/launch")
def admin_launch_booking_interview(booking_id: int, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.session_type != "live_interview":
        raise HTTPException(400, "This booking is a mentor chat, not a live coding interview.")
    sess = _ensure_booking_session(db, b)
    return {"session_id": sess.id, "booking": booking_view(db, b)}


# ==============================================================================
# Scheduled Live Coding Interviews (Admin, Student, Public Join Link)
# ==============================================================================
@router.get("/api/admin/live-interviews")
def admin_list_live_interviews(status: Optional[str] = None, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    q = select(ScheduledInterview)
    if status:
        q = q.where(ScheduledInterview.status == status)
    rows = db.exec(q.order_by(ScheduledInterview.scheduled_at.desc())).all()
    return [_scheduled_view(db, r) for r in rows]


@router.post("/api/admin/live-interviews")
def admin_create_live_interview(body: ScheduledInterviewIn, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    course = db.get(Course, body.course_id)
    if not course or not course.is_active:
        raise HTTPException(400, "Please select an active course.")
    try:
        sched = parse_iso(body.scheduled_at)
    except ValueError:
        raise HTTPException(400, "Invalid scheduled_at timestamp")
    st = db.get(Student, body.student_id) if body.student_id else None
    if body.student_id and not st:
        raise HTTPException(404, "Student not found")
    cname = st.name if st else body.candidate_name.strip()
    cemail = st.email if st else body.candidate_email.strip().lower()
    if not cname:
        raise HTTPException(400, "Select a student or enter the candidate's name.")
    mentor = db.get(Mentor, body.mentor_id) if body.mentor_id else None
    iname = body.interviewer_name.strip() or (mentor.name if mentor else "Interviewer")
    code = "LIVE-" + secrets.token_hex(4).upper()
    si = ScheduledInterview(
        join_code=code,
        student_id=st.id if st else None,
        candidate_name=cname,
        candidate_email=cemail,
        mentor_id=mentor.id if mentor else None,
        interviewer_name=iname,
        course_id=course.id,
        scheduled_at=sched,
        duration_min=body.duration_min,
        max_questions=body.max_questions,
        notes=body.notes.strip(),
        status="scheduled",
    )
    db.add(si)
    db.commit()
    db.refresh(si)
    return _scheduled_view(db, si)


@router.put("/api/admin/live-interviews/{si_id}")
def admin_update_live_interview(si_id: int, body: ScheduledInterviewUpdate, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    si = db.get(ScheduledInterview, si_id)
    if not si:
        raise HTTPException(404, "Scheduled interview not found")
    if body.status is not None:
        if body.status not in ("scheduled", "live", "completed", "cancelled"):
            raise HTTPException(400, "Invalid status")
        si.status = body.status
    if body.scheduled_at is not None:
        try:
            si.scheduled_at = parse_iso(body.scheduled_at)
        except ValueError:
            raise HTTPException(400, "Invalid scheduled_at timestamp")
    if body.duration_min is not None:
        si.duration_min = body.duration_min
    if body.interviewer_name is not None:
        si.interviewer_name = body.interviewer_name.strip()
    if body.notes is not None:
        si.notes = body.notes.strip()
    db.add(si)
    db.commit()
    db.refresh(si)
    return _scheduled_view(db, si)


@router.delete("/api/admin/live-interviews/{si_id}")
def admin_delete_live_interview(si_id: int, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    si = db.get(ScheduledInterview, si_id)
    if not si:
        raise HTTPException(404, "Scheduled interview not found")
    if si.session_id:
        si.status = "cancelled"
        db.add(si)
        db.commit()
        return {"ok": True, "cancelled": True}
    db.delete(si)
    db.commit()
    return {"ok": True, "cancelled": False}


@router.post("/api/admin/live-interviews/{si_id}/launch")
def admin_launch_live_interview(si_id: int, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    si = db.get(ScheduledInterview, si_id)
    if not si:
        raise HTTPException(404, "Scheduled interview not found")
    sess = _ensure_scheduled_session(db, si)
    return {"session_id": sess.id, "interview": _scheduled_view(db, si)}


@router.get("/api/student/live-interviews")
def student_list_live_interviews(st: Student = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.exec(
        select(ScheduledInterview).where(
            or_(ScheduledInterview.student_id == st.id, ScheduledInterview.candidate_email == st.email)
        ).order_by(ScheduledInterview.scheduled_at.desc())
    ).all()
    return [_scheduled_view(db, r) for r in rows]


@router.post("/api/student/live-interviews/{si_id}/join")
def student_join_live_interview(si_id: int, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    si = db.get(ScheduledInterview, si_id)
    if not si or (si.student_id != st.id and si.candidate_email != st.email):
        raise HTTPException(404, "Scheduled interview not found")
    if si.status == "cancelled":
        raise HTTPException(400, "This interview has been cancelled.")
    if si.status == "completed" and si.session_id:
        sess = db.get(InterviewSession, si.session_id)
        if sess:
            return {"session_id": sess.id, "access_token": sess.access_token, "status": "completed"}
    if not si.session_id and now() < as_utc(si.scheduled_at) - timedelta(minutes=10):
        raise HTTPException(400, "This live interview opens 10 minutes before the scheduled start (or once the interviewer starts it).")
    if not si.student_id:
        si.student_id = st.id
        db.add(si)
    sess = _ensure_scheduled_session(db, si)
    return {"session_id": sess.id, "access_token": sess.access_token, "status": sess.status}


@router.get("/api/live/{join_code}")
def public_live_lobby(join_code: str, db: Session = Depends(get_db)):
    si = db.exec(select(ScheduledInterview).where(ScheduledInterview.join_code == join_code.strip().upper())).first()
    if not si:
        raise HTTPException(404, "Live interview not found")
    v = _scheduled_view(db, si)
    # Hide private email on public lobby lookup
    v.pop("candidate_email", None)
    return v


@router.post("/api/live/{join_code}/join")
def public_join_live_interview(
    join_code: str,
    st: Optional[Student] = Depends(optional_student),
    db: Session = Depends(get_db),
):
    si = db.exec(select(ScheduledInterview).where(ScheduledInterview.join_code == join_code.strip().upper())).first()
    if not si:
        raise HTTPException(404, "Live interview not found")
    if si.status == "cancelled":
        raise HTTPException(400, "This interview has been cancelled.")
    if not si.session_id and now() < as_utc(si.scheduled_at) - timedelta(minutes=10):
        raise HTTPException(400, "This live interview opens 10 minutes before the scheduled start (or once the interviewer starts it).")
    if st and not si.student_id and st.email == si.candidate_email:
        si.student_id = st.id
        db.add(si)
    sess = _ensure_scheduled_session(db, si)
    return {"session_id": sess.id, "access_token": sess.access_token, "status": sess.status}
