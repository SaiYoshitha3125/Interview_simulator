"""Personalized Study Path (Zone of Proximal Development) & TF-IDF Cosine-Similarity Mentor Recommender."""
from typing import Any, Dict, List

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlmodel import Session, select

from .. import services
from ..models import Course, InterviewSession, Mentor, MentorSlot, Question, Subject, Submission, now
from .skillset import analyze_student_skillset

_FAULT_DRILLS = {
    "off_by_one_or_edge_case": "Practice writing boundary tests (empty input, 1 element, negatives, duplicates) before coding.",
    "wrong_approach": "Review canonical pattern selection (hashing, two pointers, sliding window, recursion vs. DP).",
    "correct_but_inefficient": "Focus on reducing nested O(n^2) loops to O(n) / O(n log n) with hash maps, heaps, or prefix sums.",
    "time_limit": "Eliminate redundant recomputation with memoization/tabulation and verify loop termination invariants.",
    "incomplete": "Run tests early on small helper functions to catch syntax and edge issues incrementally.",
    "blank": "Start by writing a brute-force working baseline first, then iteratively optimize.",
}


def build_student_recommendations(db: Session, student_id: int) -> Dict[str, Any]:
    """Build ZPD practice plan + cosine-similarity ranked mentor recommendations for a student."""
    skillset = analyze_student_skillset(db, student_id)
    subjects = {s.id: s for s in db.exec(select(Subject).where(Subject.is_active == True)).all()}  # noqa: E712
    courses = {c.id: c for c in db.exec(select(Course).where(Course.is_active == True)).all()}  # noqa: E712
    questions = db.exec(select(Question).where(Question.is_active == True)).all()  # noqa: E712

    # Identify passed question IDs so we recommend fresh or previously failed items
    sids = [s.id for s in db.exec(select(InterviewSession).where(InterviewSession.student_id == student_id)).all()]
    subs = db.exec(select(Submission).where(Submission.session_id.in_(sids))).all() if sids else []
    passed_qids = {x.question_id for x in subs if x.verdict == "pass"}

    # Prioritize weakest subjects from skillset analyzer (or unassessed subjects if new student)
    mastery_by_sid = {m["subject_id"]: m for m in skillset.get("subject_mastery", [])}
    study_plan: List[Dict[str, Any]] = []

    ranked_sids = sorted(
        subjects.keys(),
        key=lambda sid: (0 if sid in mastery_by_sid else 1, mastery_by_sid[sid]["mastery_pct"] if sid in mastery_by_sid else 50.0),
    )

    top_faults = [f["fault"] for f in skillset.get("fault_distribution", [])[:2]]
    for sid in ranked_sids[:4]:
        subj = subjects[sid]
        m = mastery_by_sid.get(sid)
        pct = m["mastery_pct"] if m else 50.0
        # Zone of Proximal Development: map mastery % -> logit mu, target b* = mu + 0.3
        p_clip = float(np.clip(pct / 100.0, 0.08, 0.92))
        est_mu = float(np.log(p_clip / (1.0 - p_clip)))
        target_b = round(float(np.clip(est_mu + 0.3, -2.0, 2.5)), 2)

        cand_qs = [q for q in questions if q.subject_id == sid and q.id not in passed_qids]
        if not cand_qs:
            cand_qs = [q for q in questions if q.subject_id == sid]
        cand_qs.sort(key=lambda q: abs(float(q.difficulty) - target_b))
        rec_qs = [{"id": q.id, "title": q.title, "difficulty": q.difficulty} for q in cand_qs[:2]]

        course = courses.get(subj.course_id)
        study_plan.append({
            "subject_id": sid,
            "subject": subj.name,
            "course_id": subj.course_id,
            "course": course.name if course else "",
            "current_mastery_pct": pct if m else None,
            "target_difficulty": target_b,
            "priority": "High" if (m and pct < 55) else "Medium" if (m and pct < 75) else "Explore",
            "drill": _FAULT_DRILLS.get(top_faults[0], "Solve targeted problems just above your current ability level.") if top_faults else "Build breadth across core problem patterns.",
            "recommended_questions": rec_qs,
        })

    # TF-IDF Cosine-Similarity Mentor Matching
    weak_terms = [sp["subject"] + " " + sp["course"] for sp in study_plan[:3]]
    weak_terms += [f.replace("_", " ") for f in top_faults]
    weak_terms += [c["label"] for c in sorted(skillset.get("competencies", []), key=lambda x: x["score"])[:2]]
    student_doc = " ".join(weak_terms).strip() or "algorithms python sql data structures"

    mentors = db.exec(select(Mentor).where(Mentor.is_active == True)).all()  # noqa: E712
    mentor_recs: List[Dict[str, Any]] = []
    if mentors:
        mentor_docs = []
        for mt in mentors:
            c_names = " ".join(courses[cid].name for cid in (mt.course_ids or []) if cid in courses)
            s_names = " ".join(
                subj.name for subj in subjects.values()
                if not mt.course_ids or subj.course_id in mt.course_ids
            )
            mentor_docs.append(f"{mt.name} {mt.bio} {c_names} {s_names}".strip())

        try:
            vec = TfidfVectorizer(stop_words="english")
            mat = vec.fit_transform([student_doc] + mentor_docs)
            sims = cosine_similarity(mat[0:1], mat[1:]).flatten()
        except Exception:
            sims = np.full(len(mentors), 0.5)

        weak_course_ids = {sp["course_id"] for sp in study_plan[:2] if sp.get("course_id")}
        primary_topic = study_plan[0]["subject"] if study_plan else "Interview preparation"

        for mt, sim in zip(mentors, sims):
            free_slots = len(db.exec(select(MentorSlot).where(
                MentorSlot.mentor_id == mt.id, MentorSlot.booked == False, MentorSlot.start_at > now()  # noqa: E712
            )).all())
            course_bonus = 0.25 if (not mt.course_ids or any(c in mt.course_ids for c in weak_course_ids)) else 0.0
            match_pct = round(min(99.0, max(35.0, (0.65 * float(sim) + course_bonus + 0.28) * 100.0)), 1)
            covered = [courses[cid].name for cid in (mt.course_ids or []) if cid in courses]
            mentor_recs.append({
                "mentor_id": mt.id,
                "mentor_name": mt.name,
                "bio": mt.bio,
                "courses": covered,
                "free_slots": free_slots,
                "match_pct": match_pct,
                "suggested_topic": f"Improve {primary_topic}" + (f" ({top_faults[0].replace('_', ' ')})" if top_faults else ""),
                "suggested_course_id": study_plan[0]["course_id"] if study_plan else None,
                "reason": (
                    f"Covers {', '.join(covered) if covered else 'all courses'} and aligns with your focus area ({primary_topic})."
                ),
            })
        mentor_recs.sort(key=lambda x: (-x["match_pct"], -x["free_slots"]))

    return {
        "student_id": student_id,
        "skillset_summary": skillset["summary"],
        "archetype": skillset["archetype"],
        "study_plan": study_plan,
        "recommended_mentors": mentor_recs[:3],
    }
