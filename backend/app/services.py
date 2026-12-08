"""Interview workflow: session lifecycle, evidence -> belief update -> next question -> ledger."""
import math
import secrets
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlmodel import Session, func, select

from . import engine, evidence, ledger, realtime, sandbox
from .config import ENGINE_VERSION
from .models import (AuditLog, BeliefState, Booking, CodeSnapshot, Course, ExamResult, Invite, InterviewSession, LedgerEvent, Question,
                     ResumeProfile, ScheduledInterview, Setting, Student, Subject, Submission, now)
from .timeutil import as_utc, iso

DEFAULTS: Dict[str, Any] = {
    "title": "Adaptive Technical Interview",
    "R0": 0.08, "sigma_min": 0.15, "prior_mu": 0.0, "prior_sigma": 1.0,
    "n_max": 12, "sigma_stop": 0.30, "m_random": 2,
    "w_test": 0.7, "w_approach": 0.2, "w_eff": 0.1, "edge_weight": 2.0,
    "omega_min": 0.25, "coverage_full_weight": 6.0, "paste_flag_ratio": 0.8, "paste_flag_edits": 5,
    "show_skills_during_interview": True, "show_rationale_to_candidate": True, "allow_open_sessions": True,
    "calibration_min_n": 5, "calibration_gamma": 1.0, "use_covariance_propagation": False,
    "proctor_fullscreen": False, "proctor_disable_paste": False, "proctor_webcam_check": False,
    "score_method": "performance", "marks_per_question": 10.0, "pass_mark": 50.0, "grade_a": 80.0, "grade_b": 65.0, "grade_c": 50.0, "grade_d": 35.0,
    "max_attempts_per_course": 0, "booking_min_notice_minutes": 30, "max_upcoming_bookings": 5,
}


def log_audit(db: Session, actor_role: str, actor_name: str, action: str, target: str = "", detail: Optional[Dict[str, Any]] = None) -> None:
    try:
        db.add(AuditLog(actor_role=actor_role, actor_name=actor_name, action=action, target=str(target), detail=detail or {}))
        db.commit()
    except Exception:
        db.rollback()


def record_snapshot(db: Session, sess: InterviewSession, question_id: Optional[int], code: str, event_type: str = "edit", language: str = "python") -> None:
    try:
        seq = db.exec(select(func.count()).select_from(CodeSnapshot).where(CodeSnapshot.session_id == sess.id)).one() + 1
        elapsed = max(0.0, (as_utc(now()) - as_utc(sess.started_at)).total_seconds())
        db.add(CodeSnapshot(
            session_id=sess.id, question_id=question_id, seq=seq, elapsed_s=round(elapsed, 1),
            language=(language or "python").lower(), event_type=event_type, code=(code or "")[:50_000],
        ))
        db.commit()
    except Exception:
        db.rollback()


class Conflict(Exception):
    pass


def get_settings(db: Session) -> Dict[str, Any]:
    out = dict(DEFAULTS)
    for row in db.exec(select(Setting)).all():
        if row.key in out:
            out[row.key] = row.value
    return out


def set_settings(db: Session, updates: Dict[str, Any]) -> Dict[str, Any]:
    for key, value in updates.items():
        if key not in DEFAULTS:
            raise ValueError(f"Unknown setting '{key}'")
        proto = DEFAULTS[key]
        if key == "score_method" and value not in ("performance", "ability"):
            raise ValueError("score_method must be 'performance' or 'ability'")
        try:
            value = (str(value).lower() in ("1", "true", "yes") if isinstance(value, str) else bool(value)) if isinstance(proto, bool) \
                else int(value) if isinstance(proto, int) else float(value) if isinstance(proto, float) else str(value)
        except (TypeError, ValueError):
            raise ValueError(f"Invalid value for '{key}'")
        row = db.get(Setting, key) or Setting(key=key)
        row.value = value
        db.add(row)
    db.commit()
    return get_settings(db)


def q_dict(q: Question) -> Dict[str, Any]:
    return {"id": q.id, "subject_id": q.subject_id, "title": q.title, "prompt": q.prompt, "function_name": q.function_name,
            "starter_code": q.starter_code, "difficulty": q.difficulty, "discrimination": q.discrimination,
            "test_cases": q.test_cases, "compare": q.compare, "approach_patterns": q.approach_patterns or {}, "setup_sql": q.setup_sql or "",
            "reference_loop_depth": q.reference_loop_depth, "secondary": q.secondary or [], "version": q.version}


def active_questions(db: Session) -> List[Question]:
    return db.exec(select(Question).join(Subject, Subject.id == Question.subject_id)
                   .where(Question.is_active == True, Subject.is_active == True)).all()  # noqa: E712


def bank_hash(db: Session) -> str:
    items = [{"id": q.id, "v": q.version, "s": q.subject_id, "a": q.discrimination, "b": q.difficulty,
              "t": ledger.sha(ledger.canon(q.test_cases))} for q in sorted(active_questions(db), key=lambda x: x.id)]
    return ledger.sha(ledger.canon(items))


def subject_names(db: Session) -> Dict[int, str]:
    return {s.id: s.name for s in db.exec(select(Subject)).all()}


def session_beliefs(db: Session, sess: InterviewSession) -> Dict[int, Tuple[float, float]]:
    s = sess.settings_snapshot
    b = {int(k): (float(s["prior_mu"]), float(s["prior_sigma"]) ** 2) for k in sess.weights}
    for r in db.exec(select(BeliefState).where(BeliefState.session_id == sess.id).order_by(BeliefState.id)).all():
        b[r.subject_id] = (r.mu, r.variance)
    return b


def exposure(db: Session) -> Dict[int, float]:
    total = db.exec(select(func.count()).select_from(InterviewSession)).one() or 1
    rows = db.exec(select(Submission.question_id, func.count()).group_by(Submission.question_id)).all()
    return {qid: min(1.0, n / total) for qid, n in rows}


def _pool(db: Session, sess: InterviewSession) -> Dict[int, List[Dict[str, Any]]]:
    done = {r for r in db.exec(select(Submission.question_id).where(Submission.session_id == sess.id)).all()}
    pool: Dict[int, List[Dict[str, Any]]] = {int(k): [] for k in sess.weights}
    for q in active_questions(db):
        if q.id not in done and q.subject_id in pool:
            pool[q.subject_id].append(q_dict(q))
    return pool


def public_question(q: Dict[str, Any], subject: str) -> Dict[str, Any]:
    examples = [{"args": t["args"], "expected": t["expected"]} for t in q["test_cases"]
                if not t.get("hidden") and not t.get("edge")][:2]
    b = float(q.get("difficulty") or 0.0)
    tier_idx = 0 if b < -1.0 else 1 if b < -0.2 else 2 if b < 0.6 else 3 if b < 1.3 else 4
    tier_label = ["Warm-up", "Core", "Intermediate", "Hard", "Expert"][tier_idx]
    return {"id": q["id"], "title": q["title"], "prompt": q["prompt"], "starter_code": q["starter_code"],
            "function_name": q["function_name"], "subject": subject, "examples": examples, "n_tests": len(q["test_cases"]),
            "schema": q.get("setup_sql", ""), "difficulty_tier": tier_label, "difficulty_level": tier_idx + 1}


def beliefs_view(db: Session, sess: InterviewSession) -> List[Dict[str, Any]]:
    names = subject_names(db)
    counts = dict(db.exec(select(Submission.subject_id, func.count()).where(Submission.session_id == sess.id)
                          .group_by(Submission.subject_id)).all())
    out = []
    for sid, (mu, s2) in session_beliefs(db, sess).items():
        out.append({"subject_id": sid, "subject": names.get(sid, str(sid)), "weight": sess.weights.get(str(sid), 1.0),
                    **engine.skill_summary(mu, math.sqrt(s2), counts.get(sid, 0))})
    return sorted(out, key=lambda x: x["subject_id"])


def _choose(db: Session, sess: InterviewSession, beliefs, n_done: int):
    names = subject_names(db)
    weights = {int(k): float(v) for k, v in sess.weights.items()}
    return engine.select_next(beliefs, weights, names, _pool(db, sess), exposure(db), sess.settings_snapshot,
                              f"{sess.id}:{n_done}")


def start_session(db: Session, name: str, email: str, invite_code: Optional[str], course_id: Optional[int] = None,
                  student: Optional[Student] = None, *, n_max_override: Optional[int] = None,
                  is_live_proctored: bool = False, scheduled_interview_id: Optional[int] = None,
                  interviewer_name: str = "", use_resume_weights: bool = True) -> InterviewSession:
    s = get_settings(db)
    invite = None
    if invite_code and invite_code.strip():
        invite = db.exec(select(Invite).where(Invite.code == invite_code.strip().upper())).first()
        if not invite or invite.used:
            raise ValueError("This invite code is invalid or has already been used.")
    elif not s["allow_open_sessions"] and not student and not is_live_proctored:
        raise ValueError("An invite code is required to start an interview.")
    if student:
        name, email = student.name, student.email
    if not (name or (invite and invite.candidate_name)):
        raise ValueError("Please enter your name.")
    subjects = {x.id: x for x in db.exec(select(Subject)).all()}
    by_course: Dict[Optional[int], List[Question]] = {}
    for q in active_questions(db):
        by_course.setdefault(subjects[q.subject_id].course_id, []).append(q)
    cid = (invite.course_id if invite and invite.course_id else None) or course_id
    if cid is None:
        withq = sorted(k for k in by_course if k is not None)
        cid = withq[0] if withq else None
    course = db.get(Course, cid) if cid else None
    if cid and (not course or not course.is_active):
        raise ValueError("This course is not available.")
    questions = by_course.get(cid, [])
    if not questions:
        raise ValueError("No questions are available for this course yet. Please contact the administrator.")
    limit = int(s["max_attempts_per_course"])
    if student and limit > 0 and not is_live_proctored:
        taken = db.exec(select(func.count()).select_from(InterviewSession).where(
            InterviewSession.student_id == student.id, InterviewSession.course_id == cid)).one()
        if taken >= limit:
            raise ValueError(f"You have used all {limit} attempts for this course.")
    subject_ids = sorted({q.subject_id for q in questions})
    weights = {str(i): float(subjects[i].weight) for i in subject_ids}
    if student and use_resume_weights and not (invite and invite.subject_weights):
        rp = db.exec(select(ResumeProfile).where(ResumeProfile.student_id == student.id)).first()
        if rp and rp.subject_weights:
            for k, v in rp.subject_weights.items():
                if k in weights:
                    weights[k] = float(v)
    if invite and invite.subject_weights:
        for k, v in invite.subject_weights.items():
            if k in weights:
                weights[k] = float(v)
    n_max = int(n_max_override) if n_max_override else (int(invite.max_questions) if invite and invite.max_questions else int(s["n_max"]))
    sid = uuid.uuid4().hex
    header = {"session": sid, "engine": ENGINE_VERSION, "bank": bank_hash(db), "params": ledger.sha(ledger.canon(s)),
              "weights": weights, "n_max": n_max, "course": cid}
    sess = InterviewSession(id=sid, access_token=secrets.token_urlsafe(24),
                            candidate_name=name or (invite.candidate_name if invite else ""),
                            candidate_email=email or (invite.candidate_email if invite else ""),
                            invite_code=invite.code if invite else None, student_id=student.id if student else None,
                            course_id=cid, n_max=n_max, weights=weights, settings_snapshot=s,
                            bank_hash=header["bank"], header=header, header_hash=ledger.sha(ledger.canon(header)),
                            is_live_proctored=is_live_proctored, scheduled_interview_id=scheduled_interview_id,
                            interviewer_name=interviewer_name)
    db.add(sess)
    db.flush()
    ledger.append(db, sess, "session_start", {"started_at": iso(sess.started_at),
                                              "candidate": ledger.sha(sess.candidate_email or sess.candidate_name)})
    beliefs = session_beliefs(db, sess)
    picked = _choose(db, sess, beliefs, 0)
    if not picked:
        raise ValueError("No questions are available for this course yet. Please contact the administrator.")
    q, rationale = picked
    ledger.append(db, sess, "selection", rationale)
    sess.current_question_id = q["id"]
    sess.live_question_id = q["id"]
    sess.live_code = q["starter_code"]
    if invite:
        invite.used = True
        db.add(invite)
    db.add(sess)
    db.commit()
    return sess


def grade_for(score: float, s: Dict[str, Any]) -> str:
    return "A" if score >= s["grade_a"] else "B" if score >= s["grade_b"] else "C" if score >= s["grade_c"] \
        else "D" if score >= s["grade_d"] else "F"


def compute_result(db: Session, sess: InterviewSession, reason: str = "completed") -> ExamResult:
    """Persist the exam score and marks (called once when a session completes)."""
    existing = db.exec(select(ExamResult).where(ExamResult.session_id == sess.id)).first()
    if existing:
        return existing
    s = {**DEFAULTS, **sess.settings_snapshot}
    view = beliefs_view(db, sess)
    w = {int(k): float(x) for k, x in sess.weights.items()}
    assessed = [b for b in view if b["n"] > 0 and w.get(b["subject_id"], 1.0) > 0]
    tw = sum(w.get(b["subject_id"], 1.0) for b in assessed)
    ability = sum(w.get(b["subject_id"], 1.0) * b["pct"] for b in assessed) / tw if tw else 0.0
    subs = db.exec(select(Submission).where(Submission.session_id == sess.id)).all()
    diff = {q.id: q.difficulty for q in db.exec(select(Question)).all()}
    # performance score: graded credit per answered question, weighted so harder questions count more (weight 1 to ~2.5)
    wts = [1.0 + max(0.0, x.feature_vector.get("b", diff.get(x.question_id, 0.0))) for x in subs]
    perf = 100 * sum(x.graded_response * wt for x, wt in zip(subs, wts)) / sum(wts) if subs else 0.0
    score = ability if s["score_method"] == "ability" else perf
    mpq = float(s["marks_per_question"])
    course = db.get(Course, sess.course_id) if sess.course_id else None
    ended = sess.ended_at or now()
    res = ExamResult(
        session_id=sess.id, student_id=sess.student_id, student_name=sess.candidate_name, student_email=sess.candidate_email,
        course_id=sess.course_id, course_name=course.name if course else "", score=round(score, 1), ability_score=round(ability, 1),
        grade=grade_for(score, s),
        marks_obtained=round(sum(x.graded_response for x in subs) * mpq, 1), marks_total=round(len(subs) * mpq, 1),
        questions_answered=len(subs),
        avg_tests_passed=round(100 * sum((x.feature_vector.get("T") or 0) for x in subs) / len(subs), 1) if subs else 0.0,
        duration_s=max(0, int((as_utc(ended) - as_utc(sess.started_at)).total_seconds())), finish_reason=reason, completed_at=ended,
        per_subject=[{"subject": b["subject"], "pct": b["pct"], "ci_low": b["ci_low"], "ci_high": b["ci_high"],
                      "confidence": b["confidence"], "n": b["n"]} for b in view])
    db.add(res)
    return res


def _blank_results(qd: Dict[str, Any], msg: str) -> Dict[str, Any]:
    return {"refused": False, "fatal": msg, "timed_out": False, "stdout": "", "tier": "T0",
            "tests": [{"index": i, "passed": False, "runtime_ms": 0.0, "error": msg, "got": None}
                      for i in range(len(qd["test_cases"]))]}


def execute(code: str, qd: Dict[str, Any], language: str = "python") -> Tuple[Dict[str, Any], Dict[str, Any]]:
    lang = (language or "python").strip().lower()
    feat = evidence.analyze(code, language=lang)
    if not code.strip():
        return feat, _blank_results(qd, "No code submitted")
    if not feat["parse_ok"]:
        return feat, _blank_results(qd, "Syntax error: " + feat["error"])
    return feat, sandbox.run_tests(code, qd, feat["tier"], language=lang)


def _ensure_current(sess: InterviewSession, question_id: int) -> None:
    if sess.status != "active":
        raise Conflict("This interview is already complete.")
    if question_id != sess.current_question_id:
        raise Conflict("This question is no longer the current question. Please refresh.")


def run_only(db: Session, sess: InterviewSession, question_id: int, code: str, language: str = "python") -> Dict[str, Any]:
    _ensure_current(sess, question_id)
    lang = (language or "python").strip().lower()
    qd = q_dict(db.get(Question, question_id))
    feat, res = execute(code, qd, language=lang)
    view = sandbox.candidate_view(res, qd["test_cases"])
    from .ml.complexity import analyze_code_ml
    ml_code = analyze_code_ml(code, res["tests"]) if lang == "python" else {
        "big_o": "O(n^2)" if feat.get("max_loop_depth", 0) >= 2 else "O(n)" if feat.get("max_loop_depth", 0) == 1 else "O(1)",
        "big_o_confidence": 0.72, "quality_score": 78.0, "approach_family": f"{lang.upper()} Solution",
    }
    record_snapshot(db, sess, question_id, code, event_type="run", language=lang)
    out = {"tests": view, "stdout": res.get("stdout", ""), "fatal": res.get("fatal"), "passed": sum(t["passed"] for t in view),
           "total": len(view), "risk_tier": feat.get("tier"), "language": lang, "ml_code": ml_code}
    room_id = f"session:{sess.id}"
    snap = realtime.hub.update_run(room_id, {**out, "question_id": question_id, "question_title": qd["title"]})
    realtime.hub.broadcast_sync(room_id, {"type": "run_result", "run": snap}, role_filter="interviewer")
    return out


def submit(db: Session, sess: InterviewSession, question_id: int, code: str, telemetry: Dict[str, Any], language: str = "python") -> Dict[str, Any]:
    _ensure_current(sess, question_id)
    lang = (language or "python").strip().lower()
    q = db.get(Question, question_id)
    qd = q_dict(q)
    s = sess.settings_snapshot
    feat, res = execute(code, qd, language=lang)
    sc = evidence.score_submission(code, feat, res["tests"], qd, telemetry, s, res.get("timed_out", False))
    beliefs = session_beliefs(db, sess)
    a, b = float(q.discrimination), float(q.difficulty)
    mu, s2 = beliefs[q.subject_id]
    mu2, s22, info = engine.kalman_update(mu, s2, a, b, sc["r"], sc["omega"], s["R0"], s["sigma_min"])
    beliefs[q.subject_id] = (mu2, s22)
    updated = [q.subject_id]
    seen_sec = {q.subject_id}
    sec_specs = list(qd["secondary"])
    if s.get("use_covariance_propagation"):
        from .ml.covariance import learned_secondary_couplings
        existing_sids = {int(sec["subject_id"]) for sec in sec_specs}
        for cov_sec in learned_secondary_couplings(db, q.subject_id, list(beliefs.keys())):
            if int(cov_sec["subject_id"]) not in existing_sids:
                sec_specs.append(cov_sec)
    secondary = []
    for sec in sec_specs:
        sid, lam = int(sec["subject_id"]), float(sec.get("lambda", 0.3))
        if sid in beliefs and sid not in seen_sec:
            m2, v2, _ = engine.kalman_update(*beliefs[sid], a, b, sc["r"], sc["omega"], s["R0"], s["sigma_min"], lam)
            beliefs[sid] = (m2, v2)
            updated.append(sid)
            seen_sec.add(sid)
            secondary.append({"subject_id": sid, "lambda": lam})
    sub = Submission(session_id=sess.id, question_id=q.id, subject_id=q.subject_id, code=code, verdict=sc["verdict"],
                     test_results=sandbox.candidate_view(res, qd["test_cases"]) if res["tests"] else [],
                     feature_vector={"static": feat, "T": sc["T"], "A": sc["A"], "E": sc["E"], "faults": sc["faults"],
                                     "P": info["P"], "delta": info["delta"], "tier": res.get("tier"), "b": b,
                                     "language": lang, "ml_code": sc["ml_code"]},
                     behavioral_signals={**telemetry, "telemetry_flagged": sc["telemetry_flagged"],
                                         "omega_cov": sc["omega_cov"], "omega_tel": sc["omega_tel"],
                                         "ml_integrity": sc["ml_integrity"], "voice_analysis": sc["voice_analysis"]},
                     graded_response=sc["r"], omega=sc["omega"])
    db.add(sub)
    db.flush()
    ledger.append(db, sess, "submission", {"question_id": q.id, "subject_id": q.subject_id, "a": a, "b": b, "r": sc["r"],
                                           "omega": sc["omega"], "T": sc["T"], "A": sc["A"], "E": sc["E"],
                                           "faults": sc["faults"], "verdict": sc["verdict"], "secondary": secondary,
                                           "code_hash": ledger.sha(code)})
    snap = {}
    for sid in updated:
        m, v = beliefs[sid]
        db.add(BeliefState(session_id=sess.id, subject_id=sid, mu=m, sigma=math.sqrt(v), variance=v, submission_id=sub.id))
        snap[str(sid)] = {"mu": round(m, 12), "sigma": round(math.sqrt(v), 12)}
    ledger.append(db, sess, "belief", {"beliefs": snap, "submission_id": sub.id})
    db.flush()
    n_done = db.exec(select(func.count()).select_from(Submission).where(Submission.session_id == sess.id)).one()
    weights = {int(k): float(v) for k, v in sess.weights.items()}
    pool = _pool(db, sess)
    stop = engine.should_stop(beliefs, weights, n_done, sess.n_max, float(s["sigma_stop"]),
                              any(v for k, v in pool.items() if weights.get(k, 1.0) > 0))
    next_q, rationale = None, None
    if stop:
        end = ledger.append(db, sess, "session_end", {"reason": stop, "questions": n_done})
        sess.status, sess.ended_at, sess.current_question_id = "completed", now(), None
        sess.head_hash, sess.signature = end.hash, ledger.sign(end.hash)
        compute_result(db, sess, stop)
        if sess.scheduled_interview_id:
            si = db.get(ScheduledInterview, sess.scheduled_interview_id)
            if si and si.status != "cancelled":
                si.status = "completed"
                db.add(si)
        bk = db.exec(select(Booking).where(Booking.interview_session_id == sess.id)).first()
        if bk and bk.status == "booked":
            bk.status = "completed"
            db.add(bk)
    else:
        picked = _choose(db, sess, beliefs, n_done)
        next_q, rationale = picked
        ledger.append(db, sess, "selection", rationale)
        sess.current_question_id = next_q["id"]
        sess.live_question_id = next_q["id"]
        sess.live_code = next_q["starter_code"]
        sess.live_cursor_line = 1
        sess.live_cursor_col = 1
        sess.live_updated_at = now()
    db.add(sess)
    db.commit()
    record_snapshot(db, sess, q.id, code, event_type="submit", language=lang)
    names = subject_names(db)
    room_id = f"session:{sess.id}"
    if next_q:
        realtime.hub.update_code(room_id, {
            "question_id": next_q["id"],
            "code": next_q["starter_code"],
            "cursor_line": 1,
            "cursor_col": 1,
            "updated_at": iso(now()),
        })
    realtime.hub.broadcast_sync(room_id, {
        "type": "session_update",
        "event": "completed" if stop else "submission",
        "finished": bool(stop),
        "question_id": next_q["id"] if next_q else None,
        "question_title": next_q["title"] if next_q else None,
        "verdict": sc["verdict"],
    })
    result = {"T": sc["T"], "A": sc["A"], "E": sc["E"], "r": sc["r"], "omega": sc["omega"], "verdict": sc["verdict"],
              "faults": sc["faults"], "tests": sandbox.candidate_view(res, qd["test_cases"]) if res["tests"] else [],
              "stdout": res.get("stdout", ""), "fatal": res.get("fatal"), "risk_tier": feat.get("tier"),
              "language": lang, "ml_code": sc["ml_code"], "ml_integrity": sc["ml_integrity"],
              "voice_analysis": sc["voice_analysis"]}
    return {"result": result, "finished": bool(stop), "finish_reason": stop,
            "beliefs": beliefs_view(db, sess) if s["show_skills_during_interview"] else None,
            "next_question": public_question(next_q, names[next_q["subject_id"]]) if next_q else None,
            "rationale": rationale["text"] if (rationale and s["show_rationale_to_candidate"]) else None}


def current_state(db: Session, sess: InterviewSession) -> Dict[str, Any]:
    s = sess.settings_snapshot
    names = subject_names(db)
    q = db.get(Question, sess.current_question_id) if sess.current_question_id else None
    done = db.exec(select(func.count()).select_from(Submission).where(Submission.session_id == sess.id)).one()
    rationale = None
    if q and s["show_rationale_to_candidate"]:
        last = db.exec(select(LedgerEvent).where(LedgerEvent.session_id == sess.id, LedgerEvent.type == "selection")
                       .order_by(LedgerEvent.seq.desc())).first()
        rationale = last.payload.get("text") if last else None
    return {"session_id": sess.id, "status": sess.status, "candidate_name": sess.candidate_name, "title": s["title"],
            "answered": done, "n_max": sess.n_max, "started_at": iso(sess.started_at),
            "course": (db.get(Course, sess.course_id).name if sess.course_id and db.get(Course, sess.course_id) else ""),
            "is_live_proctored": bool(sess.is_live_proctored), "interviewer_name": sess.interviewer_name or "",
            "proctoring": {
                "fullscreen": bool(s.get("proctor_fullscreen")),
                "disable_paste": bool(s.get("proctor_disable_paste")),
                "webcam_check": bool(s.get("proctor_webcam_check")),
            },
            "question": public_question(q_dict(q), names[q.subject_id]) if q else None,
            "beliefs": beliefs_view(db, sess) if s["show_skills_during_interview"] else None,
            "show_skills": bool(s["show_skills_during_interview"]), "rationale": rationale}


def build_report(db: Session, sess: InterviewSession) -> Dict[str, Any]:
    beliefs = beliefs_view(db, sess)
    assessed = [b for b in beliefs if b["n"] > 0]
    notes = []
    if assessed:
        best = max(assessed, key=lambda b: b["pct"])
        worst = min(assessed, key=lambda b: b["pct"])
        notes.append(f"Strongest area: {best['subject']} ({best['pct']}%, {best['confidence']}).")
        if worst["subject_id"] != best["subject_id"]:
            notes.append(f"Main growth area: {worst['subject']} ({worst['pct']}%, {worst['confidence']}).")
    for b in beliefs:
        if b["n"] == 0:
            notes.append(f"{b['subject']} was not assessed in this session.")
    subs = db.exec(select(Submission).where(Submission.session_id == sess.id).order_by(Submission.id)).all()
    q_all = {q.id: q for q in db.exec(select(Question)).all()}
    titles = {qid: q.title for qid, q in q_all.items()}
    names = subject_names(db)
    result = None
    if sess.status == "completed":
        row = compute_result(db, sess)
        db.commit()
        result = {k: getattr(row, k) for k in ("course_name", "score", "ability_score", "grade", "marks_obtained", "marks_total",
                                               "questions_answered", "avg_tests_passed", "duration_s")}
    from .ml.code_review import review_code_lines
    from .ml.resume import compare_resume_vs_verified
    from .ml.skillset import analyze_interview_skillset
    ml_analysis = analyze_interview_skillset(db, sess)
    resume_cmp = None
    if sess.student_id:
        rp = db.exec(select(ResumeProfile).where(ResumeProfile.student_id == sess.student_id)).first()
        if rp and rp.profile:
            resume_cmp = compare_resume_vs_verified(rp.profile, beliefs)
    return {"session_id": sess.id, "candidate_name": sess.candidate_name, "status": sess.status, "result": result,
            "started_at": iso(sess.started_at), "ended_at": iso(sess.ended_at),
            "skills": beliefs, "notes": notes,
            "submissions": [{"question": titles.get(x.question_id, str(x.question_id)), "subject": names.get(x.subject_id, ""),
                             "verdict": x.verdict, "graded_response": round(x.graded_response, 3),
                             "faults": x.feature_vector.get("faults", []), "omega": round(x.omega, 2),
                             "language": x.feature_vector.get("language", "python"),
                             "code": x.code,
                             "ml_code": x.feature_vector.get("ml_code"),
                             "voice_analysis": (x.behavioral_signals or {}).get("voice_analysis"),
                             "code_review": review_code_lines(
                                 x.code,
                                 x.feature_vector.get("ml_code"),
                                 q_all[x.question_id].reference_solution if x.question_id in q_all else "",
                             )} for x in subs],
            "ml_analysis": ml_analysis,
            "resume_comparison": resume_cmp,
            "ledger": {"engine": ENGINE_VERSION, "bank_hash": sess.bank_hash, "head_hash": sess.head_hash,
                       "signature": sess.signature, "public_key": ledger.public_key_hex()}}


def course_summaries(db: Session, include_inactive: bool = False) -> List[Dict[str, Any]]:
    subjects = db.exec(select(Subject).where(Subject.is_active == True)).all()  # noqa: E712
    qcount = dict(db.exec(select(Question.subject_id, func.count()).where(Question.is_active == True)  # noqa: E712
                          .group_by(Question.subject_id)).all())
    out = []
    for c in db.exec(select(Course).order_by(Course.id)).all():
        if not c.is_active and not include_inactive:
            continue
        subs = [s for s in subjects if s.course_id == c.id and qcount.get(s.id)]
        if not subs and not include_inactive:
            continue
        out.append({"id": c.id, "name": c.name, "description": c.description, "icon": c.icon, "is_active": c.is_active,
                    "subjects": [s.name for s in subs], "n_questions": sum(qcount.get(s.id, 0) for s in subs)})
    return out
