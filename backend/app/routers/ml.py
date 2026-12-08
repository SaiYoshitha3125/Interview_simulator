"""Machine Learning, Student Skillset Analyzer, Recommendations, and 2PL IRT Calibration API routes."""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..db import get_db
from ..ml import (
    analyze_interview_skillset,
    analyze_student_skillset,
    build_student_recommendations,
    compute_irt_calibration,
    compute_subject_covariance,
    get_complexity_metrics,
    get_integrity_metrics,
    get_skillset_metrics,
)
from ..models import InterviewSession, Question, Student
from ..schemas import CalibrationApplyIn
from ..security import require_admin, require_student
from .candidate import _auth as candidate_session_auth

router = APIRouter(prefix="/api", tags=["ml"])


@router.get("/sessions/{session_id}/ml-analysis")
def session_ml_analysis(
    sess: InterviewSession = Depends(candidate_session_auth),
    db: Session = Depends(get_db),
):
    return analyze_interview_skillset(db, sess)


@router.get("/student/skillset")
def student_skillset(
    st: Student = Depends(require_student),
    db: Session = Depends(get_db),
):
    return analyze_student_skillset(db, st.id)


@router.get("/student/recommendations")
def student_recommendations(
    st: Student = Depends(require_student),
    db: Session = Depends(get_db),
):
    return build_student_recommendations(db, st.id)


@router.get("/admin/sessions/{session_id}/ml-analysis")
def admin_session_ml_analysis(
    session_id: str,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    sess = db.get(InterviewSession, session_id)
    if not sess:
        raise HTTPException(404, "Session not found")
    return analyze_interview_skillset(db, sess)


@router.get("/admin/students/{student_id}/skillset")
def admin_student_skillset(
    student_id: int,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    st = db.get(Student, student_id)
    if not st:
        raise HTTPException(404, "Student not found")
    return analyze_student_skillset(db, student_id)


@router.get("/admin/calibration/irt")
def admin_calibration_irt(
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return compute_irt_calibration(db)


@router.post("/admin/calibration/apply")
def admin_calibration_apply(
    body: CalibrationApplyIn,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    updated: List[Dict[str, Any]] = []
    for item in body.items:
        q = db.get(Question, item.question_id)
        if not q:
            raise HTTPException(404, f"Question {item.question_id} not found")
        q.difficulty = round(float(item.difficulty), 3)
        q.discrimination = round(float(item.discrimination), 3)
        q.version += 1
        db.add(q)
        updated.append({
            "question_id": q.id,
            "title": q.title,
            "difficulty": q.difficulty,
            "discrimination": q.discrimination,
            "version": q.version,
        })
    db.commit()
    from .. import services
    services.log_audit(db, "admin", _admin, "calibration_apply", f"{len(updated)} questions", {"question_ids": [u["question_id"] for u in updated]})
    return {"applied": len(updated), "questions": updated}


@router.get("/admin/ml/overview")
def admin_ml_overview(
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    students = db.exec(select(Student).order_by(Student.id)).all()
    student_profiles: List[Dict[str, Any]] = []
    for st in students[:50]:
        prof = analyze_student_skillset(db, st.id)
        top_role = (
            max(prof["role_readiness"], key=lambda r: r["readiness_pct"])
            if prof.get("role_readiness")
            else None
        )
        student_profiles.append({
            "student_id": st.id,
            "name": st.name,
            "email": st.email,
            "sessions_count": prof.get("sessions_count", 0),
            "analyzed_answers": prof.get("analyzed_answers", 0),
            "overall_skill_index": prof.get("overall_skill_index", 0.0),
            "archetype": prof.get("archetype", {}),
            "top_role": top_role,
            "competencies": prof.get("competencies", []),
            "strengths": prof.get("strengths", []),
            "weaknesses": prof.get("weaknesses", []),
            "integrity_summary": prof.get("integrity_summary", {}),
            "summary": prof.get("summary", ""),
        })
    student_profiles.sort(key=lambda x: (-x["analyzed_answers"], -x["overall_skill_index"]))

    return {
        "models": {
            "complexity_and_quality": get_complexity_metrics(),
            "behavioral_integrity": get_integrity_metrics(),
            "skillset_and_readiness": get_skillset_metrics(),
        },
        "covariance": compute_subject_covariance(db),
        "student_profiles": student_profiles,
    }
