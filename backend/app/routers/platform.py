"""Platform features: Resume Skill Matcher, Gamified Skill Badges, Peer Mock-Interview Rooms,
AST Plagiarism Detector, Session Replay DVR, Admin Audit Logs, Public Verification & PDF Certificates."""
import secrets
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlmodel import Session, or_, select

from .. import certificate, ledger, realtime, services
from ..db import get_db
from ..ml import analyze_interview_skillset, detect_plagiarism, extract_resume_text, parse_resume_profile
from ..models import (AuditLog, CodeSnapshot, Course, ExamResult, InterviewSession, PeerRoom, Question,
                      ResumeProfile, Student, Submission, now)
from ..schemas import PeerRoomIn, ResumeTextIn
from ..security import require_admin, require_student
from ..timeutil import iso
from .candidate import _auth as candidate_session_auth

router = APIRouter(prefix="/api", tags=["platform"])


# ==============================================================================
# 1. Resume-to-Interview Skill Matcher
# ==============================================================================
def _save_resume(db: Session, st: Student, filename: str, text: str) -> Dict[str, Any]:
    prof = parse_resume_profile(db, text)
    row = db.exec(select(ResumeProfile).where(ResumeProfile.student_id == st.id)).first()
    if not row:
        row = ResumeProfile(student_id=st.id)
    row.filename = filename[:180]
    row.raw_text = text[:40_000]
    row.claimed_skills = prof["claimed_skills"]
    row.subject_weights = prof["subject_weights"]
    row.profile = prof
    row.updated_at = now()
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "filename": row.filename,
        "updated_at": iso(row.updated_at),
        "claimed_skills": row.claimed_skills,
        "subject_weights": row.subject_weights,
        "subject_matches": prof["subject_matches"],
        "word_count": prof["word_count"],
        "excerpt": prof["excerpt"],
    }


@router.get("/student/resume")
def get_student_resume(st: Student = Depends(require_student), db: Session = Depends(get_db)):
    row = db.exec(select(ResumeProfile).where(ResumeProfile.student_id == st.id)).first()
    if not row:
        return {"uploaded": False}
    prof = row.profile or {}
    return {
        "uploaded": True,
        "filename": row.filename,
        "updated_at": iso(row.updated_at),
        "claimed_skills": row.claimed_skills,
        "subject_weights": row.subject_weights,
        "subject_matches": prof.get("subject_matches", []),
        "word_count": prof.get("word_count", 0),
        "excerpt": prof.get("excerpt", ""),
    }


@router.post("/student/resume/upload")
async def upload_student_resume(
    file: UploadFile = File(...),
    st: Student = Depends(require_student),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if not raw or len(raw) > 5 * 1024 * 1024:
        raise HTTPException(400, "Resume file must be between 1 byte and 5 MB.")
    text = extract_resume_text(raw, file.filename or "")
    if len(text.strip()) < 10:
        raise HTTPException(400, "Could not extract readable text from that file. Upload a text-based PDF or .txt resume.")
    return {"uploaded": True, **_save_resume(db, st, file.filename or "resume.pdf", text)}


@router.post("/student/resume/text")
def save_student_resume_text(
    body: ResumeTextIn,
    st: Student = Depends(require_student),
    db: Session = Depends(get_db),
):
    return {"uploaded": True, **_save_resume(db, st, body.filename, body.text)}


# ==============================================================================
# 2. Gamified Skill Badges & Progress Trend
# ==============================================================================
@router.get("/student/badges")
def student_badges(st: Student = Depends(require_student), db: Session = Depends(get_db)):
    sessions = db.exec(select(InterviewSession).where(InterviewSession.student_id == st.id)).all()
    sids = [s.id for s in sessions]
    subs = db.exec(select(Submission).where(Submission.session_id.in_(sids))).all() if sids else []
    results = db.exec(select(ExamResult).where(ExamResult.student_id == st.id).order_by(ExamResult.completed_at.asc())).all()
    peer_hosted = db.exec(select(PeerRoom).where(PeerRoom.host_student_id == st.id)).all()

    passed_subs = [s for s in subs if s.verdict == "pass"]
    optimal_subs = [
        s for s in passed_subs
        if (s.feature_vector.get("ml_code") or {}).get("big_o") in ("O(1)", "O(log n)", "O(n)", "O(n log n)")
    ]
    high_qual = [s for s in subs if float((s.feature_vector.get("ml_code") or {}).get("quality_score") or 0) >= 82.0]
    langs = {s.feature_vector.get("language", "python") for s in subs}
    courses_done = {r.course_id for r in results if r.course_id}
    any_grade_a = any(r.grade == "A" for r in results)
    clean_integrity = bool(subs) and all(
        ((s.behavioral_signals or {}).get("ml_integrity") or {}).get("risk_level", "low") == "low"
        for s in subs
    )
    edge_clean_n = sum(
        1 for s in passed_subs if "off_by_one_or_edge_case" not in (s.feature_vector.get("faults") or [])
    )
    voice_n = sum(1 for s in subs if ((s.behavioral_signals or {}).get("voice_analysis") or {}).get("has_voice"))

    catalog = [
        ("first_pass", "🎯 First Blood", "Passed your first coding challenge", len(passed_subs) >= 1, min(1, len(passed_subs)), 1),
        ("big_o_opt", "⚡ Big-O Optimizer", "Solved 3+ problems in O(n log n) or faster", len(optimal_subs) >= 3, min(3, len(optimal_subs)), 3),
        ("edge_guard", "🛡️ Edge-Case Guardian", "4+ clean passes with zero boundary faults", edge_clean_n >= 4, min(4, edge_clean_n), 4),
        ("clean_coder", "✨ Clean Coder", "Achieved 82+ ML Code Quality on 2+ answers", len(high_qual) >= 2, min(2, len(high_qual)), 2),
        ("integrity_star", "🔒 Authentic Builder", "100% low-risk behavioral integrity record", clean_integrity, 1 if clean_integrity else 0, 1),
        ("grade_a", "🏆 Honor Roll (Grade A)", "Earned Grade A on an adaptive exam", any_grade_a, 1 if any_grade_a else 0, 1),
        ("polyglot", "🌐 Polyglot Coder", "Submitted solutions in 2+ programming languages", len(langs) >= 2, min(2, len(langs)), 2),
        ("explorer", "🧭 Multi-Track Explorer", "Completed exams across 2+ courses", len(courses_done) >= 2, min(2, len(courses_done)), 2),
        ("communicator", "🎙️ Clear Communicator", "Explained your approach via Voice Analyzer", voice_n >= 1, min(1, voice_n), 1),
        ("peer_mentor", "🤝 Peer Mock Host", "Hosted a peer mock interview room", len(peer_hosted) >= 1, min(1, len(peer_hosted)), 1),
    ]
    badges = [
        {"id": k, "title": t, "description": d, "earned": bool(ok), "current": cur, "target": tgt}
        for k, t, d, ok, cur, tgt in catalog
    ]
    earned_n = sum(1 for b in badges if b["earned"])
    xp = len(passed_subs) * 25 + len(results) * 60 + earned_n * 50

    trend = [
        {"exam": i + 1, "course": r.course_name, "score": r.score, "ability": r.ability_score, "grade": r.grade, "date": iso(r.completed_at)[:10]}
        for i, r in enumerate(results[-12:])
    ]
    return {
        "xp": xp,
        "level": 1 + xp // 250,
        "earned_count": earned_n,
        "total_badges": len(badges),
        "badges": badges,
        "trend": trend,
    }


# ==============================================================================
# 3. Peer Mock-Interview Rooms
# ==============================================================================
def _peer_view(db: Session, pr: PeerRoom, viewer_id: int) -> Dict[str, Any]:
    host = db.get(Student, pr.host_student_id)
    guest = db.get(Student, pr.guest_student_id) if pr.guest_student_id else None
    course = db.get(Course, pr.course_id)
    return {
        "id": pr.id,
        "code": pr.code,
        "course_id": pr.course_id,
        "course": course.name if course else "",
        "host_name": host.name if host else "",
        "guest_name": guest.name if guest else "",
        "role": "host" if pr.host_student_id == viewer_id else "guest",
        "status": pr.status,
        "interview_session_id": pr.interview_session_id,
        "created_at": iso(pr.created_at),
    }


@router.get("/student/peer-rooms")
def list_peer_rooms(st: Student = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.exec(
        select(PeerRoom).where(or_(PeerRoom.host_student_id == st.id, PeerRoom.guest_student_id == st.id))
        .order_by(PeerRoom.id.desc())
    ).all()
    return [_peer_view(db, r, st.id) for r in rows[:20]]


@router.post("/student/peer-rooms")
def create_peer_room(body: PeerRoomIn, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    course = db.get(Course, body.course_id)
    if not course or not course.is_active:
        raise HTTPException(400, "Select an active course.")
    pr = PeerRoom(code="PEER-" + secrets.token_hex(3).upper(), host_student_id=st.id, course_id=course.id, status="waiting")
    db.add(pr)
    db.commit()
    db.refresh(pr)
    return _peer_view(db, pr, st.id)


@router.post("/student/peer-rooms/{code}/join")
def join_peer_room(code: str, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    pr = db.exec(select(PeerRoom).where(PeerRoom.code == code.strip().upper())).first()
    if not pr:
        raise HTTPException(404, "Peer mock room not found.")
    if pr.host_student_id == st.id:
        raise HTTPException(400, "You are the host interviewer of this room. Share the code with a peer to join as candidate.")
    if pr.guest_student_id and pr.guest_student_id != st.id:
        raise HTTPException(409, "Another student has already joined this peer mock room.")
    host = db.get(Student, pr.host_student_id)
    if not pr.interview_session_id:
        sess = services.start_session(
            db, st.name, st.email, None, pr.course_id, st,
            is_live_proctored=True, interviewer_name=f"{host.name if host else 'Peer'} (Peer Mock)",
        )
        pr.guest_student_id = st.id
        pr.interview_session_id = sess.id
        pr.status = "live"
        db.add(pr)
        db.commit()
    else:
        sess = db.get(InterviewSession, pr.interview_session_id)
    return {"session_id": sess.id, "access_token": sess.access_token, "room": _peer_view(db, pr, st.id)}


@router.get("/student/peer-rooms/{code}/host-view")
def peer_host_view(code: str, st: Student = Depends(require_student), db: Session = Depends(get_db)):
    pr = db.exec(select(PeerRoom).where(PeerRoom.code == code.strip().upper())).first()
    if not pr or pr.host_student_id != st.id:
        raise HTTPException(404, "Peer room not found.")
    if not pr.interview_session_id:
        return {"room": _peer_view(db, pr, st.id), "ready": False}
    sess = db.get(InterviewSession, pr.interview_session_id)
    if not sess:
        return {"room": _peer_view(db, pr, st.id), "ready": False}
    q = db.get(Question, sess.current_question_id) if sess.current_question_id else None
    snames = services.subject_names(db)
    room_id = f"session:{sess.id}"
    cached = realtime.hub.get_code(room_id)
    return {
        "room": _peer_view(db, pr, st.id),
        "ready": True,
        "session": {"id": sess.id, "candidate_name": sess.candidate_name, "status": sess.status, "n_max": sess.n_max},
        "current_question": {
            "id": q.id, "title": q.title, "subject": snames.get(q.subject_id, ""),
            "prompt": q.prompt, "function_name": q.function_name, "starter_code": q.starter_code,
        } if q else None,
        "live_code": cached or {"question_id": sess.live_question_id, "code": sess.live_code or (q.starter_code if q else "")},
        "last_run": realtime.hub.get_run(room_id),
        "beliefs": services.beliefs_view(db, sess),
        "ml_analysis": analyze_interview_skillset(db, sess),
    }


# ==============================================================================
# 4. Admin AST Plagiarism Detector, Session Replay DVR & Audit Logs
# ==============================================================================
@router.get("/admin/ml/plagiarism")
def admin_plagiarism(threshold: float = 0.80, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    return detect_plagiarism(db, threshold=max(0.5, min(0.99, threshold)))


def build_replay_payload(db: Session, sess: InterviewSession) -> Dict[str, Any]:
    titles = {q.id: q.title for q in db.exec(select(Question)).all()}
    snaps = db.exec(select(CodeSnapshot).where(CodeSnapshot.session_id == sess.id).order_by(CodeSnapshot.id.asc())).all()
    if not snaps:
        # Fallback to submissions if session predates snapshot logging
        subs = db.exec(select(Submission).where(Submission.session_id == sess.id).order_by(Submission.id.asc())).all()
        frames = [
            {
                "seq": i + 1, "question_id": s.question_id, "question_title": titles.get(s.question_id, ""),
                "elapsed_s": float((i + 1) * 60), "language": s.feature_vector.get("language", "python"),
                "event_type": "submit", "code": s.code, "created_at": iso(s.created_at),
            }
            for i, s in enumerate(subs)
        ]
    else:
        frames = [
            {
                "seq": sn.seq, "question_id": sn.question_id, "question_title": titles.get(sn.question_id, ""),
                "elapsed_s": sn.elapsed_s, "language": sn.language, "event_type": sn.event_type,
                "code": sn.code, "created_at": iso(sn.created_at),
            }
            for sn in snaps
        ]
    return {"session_id": sess.id, "candidate_name": sess.candidate_name, "count": len(frames), "frames": frames}


@router.get("/admin/sessions/{session_id}/replay")
def admin_session_replay(session_id: str, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    sess = db.get(InterviewSession, session_id)
    if not sess:
        raise HTTPException(404, "Session not found")
    return build_replay_payload(db, sess)


@router.get("/admin/audit-logs")
def admin_audit_logs(limit: int = 100, _: str = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.exec(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(500, max(10, limit)))).all()
    return [
        {
            "id": r.id, "actor_role": r.actor_role, "actor_name": r.actor_name,
            "action": r.action, "target": r.target, "detail": r.detail, "created_at": iso(r.created_at),
        }
        for r in rows
    ]


# ==============================================================================
# 5. Public Cryptographic Verification Page & Verified PDF Certificate
# ==============================================================================
def _build_public_verification(db: Session, sess: InterviewSession) -> Dict[str, Any]:
    if sess.status != "completed":
        raise HTTPException(409, "Verification certificates are issued once an interview is completed.")
    ver = ledger.verify_session(db, sess)
    row = services.compute_result(db, sess)
    db.commit()
    ml = analyze_interview_skillset(db, sess)
    top_role = max(ml["role_readiness"], key=lambda r: r["readiness_pct"]) if ml.get("role_readiness") else None
    return {
        "session_id": sess.id,
        "candidate_name": sess.candidate_name,
        "course_name": row.course_name,
        "started_at": iso(sess.started_at),
        "ended_at": iso(sess.ended_at),
        "score": row.score,
        "ability_score": row.ability_score,
        "grade": row.grade,
        "questions_answered": row.questions_answered,
        "avg_tests_passed": row.avg_tests_passed,
        "skills": services.beliefs_view(db, sess),
        "overall_skill_index": ml.get("overall_skill_index", 0),
        "archetype": ml.get("archetype", {}),
        "competencies": ml.get("competencies", []),
        "role_readiness": ml.get("role_readiness", []),
        "top_role": top_role,
        "verified": bool(ver.get("ok")),
        "checks": ver.get("checks", []),
        "engine": sess.header.get("engine", "1.0"),
        "bank_hash": sess.bank_hash,
        "head_hash": sess.head_hash,
        "signature": sess.signature,
        "public_key": ledger.public_key_hex(),
    }


@router.get("/public/verify/{session_id}")
def public_verify_session(session_id: str, db: Session = Depends(get_db)):
    sess = db.get(InterviewSession, session_id)
    if not sess:
        raise HTTPException(404, "Session not found")
    return _build_public_verification(db, sess)


@router.get("/public/verify/{session_id}/certificate.pdf")
def public_certificate_pdf(session_id: str, request: Request, db: Session = Depends(get_db)):
    sess = db.get(InterviewSession, session_id)
    if not sess:
        raise HTTPException(404, "Session not found")
    payload = _build_public_verification(db, sess)
    base = str(request.base_url).rstrip("/")
    pdf_bytes = certificate.generate_certificate_pdf(payload, f"{base}/verify/{session_id}")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="verified-certificate-{session_id[:8]}.pdf"'},
    )


@router.get("/sessions/{session_id}/certificate.pdf")
def session_certificate_pdf(request: Request, sess: InterviewSession = Depends(candidate_session_auth), db: Session = Depends(get_db)):
    payload = _build_public_verification(db, sess)
    base = str(request.base_url).rstrip("/")
    pdf_bytes = certificate.generate_certificate_pdf(payload, f"{base}/verify/{sess.id}")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="verified-certificate-{sess.id[:8]}.pdf"'},
    )
