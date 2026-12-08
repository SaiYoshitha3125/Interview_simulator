"""Student Skillset Analyzer Model (KMeans Archetypes + Multi-Role LogisticRegression + SHAP-style XAI)
and Live Interviewer Co-Pilot."""
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
from sklearn.cluster import KMeans
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlmodel import Session, select

from .. import services
from ..config import DATA_DIR
from ..models import Course, ExamResult, InterviewSession, Question, Student, Subject, Submission
from .complexity import BIG_O_RANK, analyze_code_ml
from .covariance import multivariate_kalman_session
from .integrity import analyze_integrity_ml

COMPETENCY_KEYS = [
    ("problem_solving", "Algorithmic Problem Solving"),
    ("complexity_ds", "Complexity & Data Structures"),
    ("edge_case_rigor", "Edge-Case & Testing Rigor"),
    ("code_quality", "Code Quality & Readability"),
    ("debugging_discipline", "Debugging & Iteration"),
    ("breadth_consistency", "Subject Breadth & Consistency"),
]

ROLE_SPECS = [
    ("sde", "Software Development Engineer (SDE)", [0.28, 0.24, 0.18, 0.12, 0.08, 0.10], 64.0),
    ("backend_algo", "Algorithms & Backend Engineer", [0.30, 0.30, 0.18, 0.10, 0.06, 0.06], 68.0),
    ("python_dev", "Python Application Developer", [0.20, 0.16, 0.18, 0.24, 0.12, 0.10], 60.0),
    ("sql_data", "SQL & Data Engineer", [0.22, 0.14, 0.22, 0.18, 0.10, 0.14], 60.0),
]

ARCHETYPES = [
    ("Algorithmic Optimizer", "Solves difficult problems with optimal Big-O complexity, strong data structures, and clean edge-case discipline."),
    ("Pragmatic Builder", "Consistently passes functional tests with readable, maintainable code and steady iterative debugging."),
    ("Fast Prototyper (Needs Rigor)", "Reaches working ideas quickly, but misses edge cases or leaves suboptimal loop complexity unoptimized."),
    ("Methodical Debugger", "Carefully iterates with frequent test runs and clean code structure; ready to push into harder algorithmic topics."),
    ("Foundational Learner", "Building core syntax, problem decomposition, and data-structure fundamentals; benefits from guided practice."),
]

_MODEL_CACHE: Optional[Dict[str, Any]] = None
_MODEL_VERSION = 1


def _generate_skillset_data() -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    rng = np.random.default_rng(77)
    centers = np.array([
        [86, 88, 84, 85, 78, 82],  # Algorithmic Optimizer
        [74, 70, 75, 82, 78, 72],  # Pragmatic Builder
        [72, 54, 48, 66, 45, 62],  # Fast Prototyper
        [58, 56, 66, 74, 84, 58],  # Methodical Debugger
        [34, 32, 30, 46, 42, 36],  # Foundational Learner
    ], dtype=float)

    X_list = []
    for c in centers:
        pts = np.clip(rng.normal(c, 9.0, size=(80, 6)), 5.0, 99.0)
        X_list.append(pts)
    X = np.vstack(X_list)

    y_roles: Dict[str, np.ndarray] = {}
    for key, _, w, thresh in ROLE_SPECS:
        w_arr = np.array(w, dtype=float)
        score = X @ w_arr + rng.normal(0.0, 3.0, size=len(X))
        y_roles[key] = (score >= thresh).astype(int)
    return X, y_roles


def _load_or_train() -> Dict[str, Any]:
    global _MODEL_CACHE
    if _MODEL_CACHE is not None:
        return _MODEL_CACHE
    model_path = Path(DATA_DIR) / "ml_skillset.joblib"
    if model_path.exists():
        try:
            bundle = joblib.load(model_path)
            if bundle.get("version") == _MODEL_VERSION:
                _MODEL_CACHE = bundle
                return bundle
        except Exception:
            pass

    X, y_roles = _generate_skillset_data()
    km = KMeans(n_clusters=len(ARCHETYPES), random_state=42, n_init=10)
    km.fit(X)
    # Match discovered KMeans centroids to canonical archetypes by nearest Euclidean distance
    canonical = np.array([
        [86, 88, 84, 85, 78, 82],
        [74, 70, 75, 82, 78, 72],
        [72, 54, 48, 66, 45, 62],
        [58, 56, 66, 74, 84, 58],
        [34, 32, 30, 46, 42, 36],
    ], dtype=float)
    cluster_to_arch: Dict[int, int] = {}
    used = set()
    for c_idx in range(len(ARCHETYPES)):
        dists = [(float(np.linalg.norm(km.cluster_centers_[c_idx] - canonical[a_idx])), a_idx) for a_idx in range(len(ARCHETYPES)) if a_idx not in used]
        best_a = min(dists)[1]
        cluster_to_arch[c_idx] = best_a
        used.add(best_a)

    role_models: Dict[str, Any] = {}
    role_aucs: Dict[str, float] = {}
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    for key, _, _, _ in ROLE_SPECS:
        pipe = Pipeline([("scaler", StandardScaler()), ("lr", LogisticRegression(C=1.0, max_iter=500, random_state=42))])
        auc = float(np.mean(cross_val_score(pipe, X, y_roles[key], cv=cv, scoring="roc_auc")))
        pipe.fit(X, y_roles[key])
        role_models[key] = pipe
        role_aucs[key] = round(auc, 4)

    bundle = {
        "version": _MODEL_VERSION,
        "kmeans": km,
        "cluster_to_arch": cluster_to_arch,
        "role_models": role_models,
        "x_mean": X.mean(axis=0),
        "metrics": {
            "model": "KMeans Archetype Clustering + Multi-Role LogisticRegression (SHAP-style XAI)",
            "samples": int(len(X)),
            "archetypes": [a[0] for a in ARCHETYPES],
            "role_cv_roc_auc": role_aucs,
        },
    }
    try:
        joblib.dump(bundle, model_path)
    except Exception:
        pass
    _MODEL_CACHE = bundle
    return bundle


def _analyze_submissions_core(
    subs: List[Submission],
    qmap: Dict[int, Question],
    subject_names: Dict[int, str],
    beliefs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Core skillset analysis engine over any list of submissions (single interview or cross-exam student history)."""
    if not subs:
        return {
            "analyzed_answers": 0,
            "competencies": [{"key": k, "label": lbl, "score": 0.0} for k, lbl in COMPETENCY_KEYS],
            "archetype": {"name": "Not Yet Assessed", "description": "Complete at least one coding answer to generate your ML skillset profile."},
            "role_readiness": [],
            "xai_drivers": [],
            "strengths": [],
            "weaknesses": [],
            "fault_distribution": [],
            "complexity_distribution": [],
            "subject_mastery": [],
            "integrity_summary": {"avg_authenticity": 100.0, "high_risk_count": 0, "risk_level": "low"},
            "overall_skill_index": 0.0,
            "summary": "No answers submitted yet.",
        }

    # Per-answer ML enrichment (reuses persisted ML fields if present, otherwise computes on the fly)
    weighted_perf_num = 0.0
    weighted_perf_den = 0.0
    eff_scores: List[float] = []
    qual_scores: List[float] = []
    edge_scores: List[float] = []
    debug_scores: List[float] = []
    auth_scores: List[float] = []
    high_risk_n = 0

    fault_counter: Counter = Counter()
    bigo_counter: Counter = Counter()
    approach_counter: Counter = Counter()
    by_subject: Dict[int, List[float]] = {}
    by_subject_big_o: Dict[int, List[str]] = {}
    answer_cards: List[Dict[str, Any]] = []

    for sub in subs:
        fv = sub.feature_vector or {}
        tel = sub.behavioral_signals or {}
        q = qmap.get(sub.question_id)
        b = float(fv.get("b", q.difficulty if q else 0.0))
        diff_w = 1.0 + max(0.0, b)
        r = float(sub.graded_response)
        T = float(fv.get("T") or 0.0)
        A = float(fv.get("A") or T)
        E = float(fv.get("E") if fv.get("E") is not None else 1.0)
        faults = list(fv.get("faults") or [])

        ml_code = fv.get("ml_code") or analyze_code_ml(sub.code, sub.test_results)
        ml_int = tel.get("ml_integrity") or analyze_integrity_ml(tel, len(sub.code or ""))

        weighted_perf_num += r * diff_w
        weighted_perf_den += diff_w

        # Complexity & Data Structures score
        comp_score = 100.0 * (0.55 * E + 0.45 * A)
        if ml_code.get("big_o") in ("O(1)", "O(log n)", "O(n)", "O(n log n)") and T >= 0.7:
            comp_score = min(100.0, comp_score + 8.0)
        eff_scores.append(comp_score)

        # Code quality
        qual_scores.append(float(ml_code.get("quality_score") or (70.0 if T >= 0.5 else 35.0)))

        # Edge-case & hidden test rigor
        tlist = sub.test_results or []
        edge_tests = [t for t in tlist if t.get("edge") or t.get("hidden")]
        if edge_tests:
            edge_pct = 100.0 * sum(1 for t in edge_tests if t.get("passed")) / len(edge_tests)
        else:
            edge_pct = 100.0 * T
        if "off_by_one_or_edge_case" in faults:
            edge_pct = min(edge_pct, 55.0)
        edge_scores.append(edge_pct)

        # Debugging & iteration discipline
        runs = int(tel.get("runs_before_submit") or 0)
        d_score = 55.0 + min(25.0, runs * 10.0) + (20.0 if T >= 0.99 else 10.0 if T >= 0.5 else 0.0)
        if "incomplete" in faults or "blank" in faults:
            d_score = max(10.0, d_score - 35.0)
        if "time_limit" in faults:
            d_score = max(15.0, d_score - 20.0)
        debug_scores.append(min(100.0, d_score))

        # Integrity
        auth = float(ml_int.get("authenticity_score", 95.0))
        auth_scores.append(auth)
        if ml_int.get("risk_level") == "high":
            high_risk_n += 1

        for fl in faults:
            fault_counter[fl] += 1
        if ml_code.get("big_o") and ml_code["big_o"] != "N/A":
            bigo_counter[ml_code["big_o"]] += 1
        if ml_code.get("approach_family"):
            approach_counter[ml_code["approach_family"]] += 1

        by_subject.setdefault(sub.subject_id, []).append(r)
        if ml_code.get("big_o") and ml_code["big_o"] != "N/A":
            by_subject_big_o.setdefault(sub.subject_id, []).append(ml_code["big_o"])

        answer_cards.append({
            "question": q.title if q else f"Q#{sub.question_id}",
            "subject": subject_names.get(sub.subject_id, str(sub.subject_id)),
            "verdict": sub.verdict,
            "r": round(r, 3),
            "big_o": ml_code.get("big_o", "N/A"),
            "quality_score": ml_code.get("quality_score", 0.0),
            "approach_family": ml_code.get("approach_family", ""),
            "authenticity_score": auth,
            "risk_level": ml_int.get("risk_level", "low"),
            "faults": faults,
        })

    # 6 Core Competency Scores (0-100)
    problem_solving = round(100.0 * weighted_perf_num / max(1e-6, weighted_perf_den), 1)
    complexity_ds = round(float(np.mean(eff_scores)), 1)
    edge_case_rigor = round(float(np.mean(edge_scores)), 1)
    code_quality = round(float(np.mean(qual_scores)), 1)
    debugging_discipline = round(float(np.mean(debug_scores)), 1)

    # Subject breadth & consistency
    subj_avgs = [100.0 * float(np.mean(vs)) for vs in by_subject.values()]
    if beliefs:
        assessed_b = [b for b in beliefs if b.get("n", 0) > 0]
        if assessed_b:
            mean_pct = float(np.mean([b["pct"] for b in assessed_b]))
            spread = float(np.std([b["pct"] for b in assessed_b])) if len(assessed_b) > 1 else 0.0
            breadth_consistency = round(float(np.clip(mean_pct - 0.35 * spread + min(12.0, len(assessed_b) * 3.0), 0.0, 100.0)), 1)
        else:
            breadth_consistency = round(float(np.mean(subj_avgs)), 1)
    else:
        spread = float(np.std(subj_avgs)) if len(subj_avgs) > 1 else 0.0
        breadth_consistency = round(float(np.clip(float(np.mean(subj_avgs)) - 0.3 * spread + min(10.0, len(subj_avgs) * 2.5), 0.0, 100.0)), 1)

    vec = np.array([
        problem_solving,
        complexity_ds,
        edge_case_rigor,
        code_quality,
        debugging_discipline,
        breadth_consistency,
    ], dtype=float)

    bundle = _load_or_train()
    cluster_id = int(bundle["kmeans"].predict(vec.reshape(1, -1))[0])
    arch_idx = bundle["cluster_to_arch"].get(cluster_id, 0)
    arch_name, arch_desc = ARCHETYPES[arch_idx]

    # Multi-role readiness + additive SHAP-style attributions (w_j * (x_scaled_j - baseline_j))
    role_readiness = []
    primary_xai: List[Dict[str, Any]] = []
    for key, title, _, _ in ROLE_SPECS:
        pipe = bundle["role_models"][key]
        prob = float(pipe.predict_proba(vec.reshape(1, -1))[0][1])
        # Slight domain boost if student demonstrated strong SQL or Python subjects
        subj_names_done = {subject_names.get(sid, "").lower() for sid in by_subject}
        if key == "sql_data" and any("sql" in n for n in subj_names_done):
            sql_vals = [100.0 * float(np.mean(v)) for sid, v in by_subject.items() if "sql" in subject_names.get(sid, "").lower()]
            if sql_vals:
                prob = float(np.clip(0.55 * prob + 0.45 * (np.mean(sql_vals) / 100.0), 0.02, 0.99))
        readiness_pct = round(100.0 * prob, 1)
        level = "Strong fit" if readiness_pct >= 75 else "Moderate fit" if readiness_pct >= 55 else "Developing"
        role_readiness.append({"key": key, "role": title, "readiness_pct": readiness_pct, "level": level})

        if key == "sde":
            scaler = pipe.named_steps["scaler"]
            lr = pipe.named_steps["lr"]
            z = (vec - scaler.mean_) / np.where(scaler.scale_ == 0, 1.0, scaler.scale_)
            z_base = (bundle["x_mean"] - scaler.mean_) / np.where(scaler.scale_ == 0, 1.0, scaler.scale_)
            contribs = lr.coef_[0] * (z - z_base)
            for (ckey, clbl), val, c in zip(COMPETENCY_KEYS, vec, contribs):
                primary_xai.append({
                    "feature": clbl,
                    "key": ckey,
                    "score": round(float(val), 1),
                    "impact": round(float(c), 3),
                    "direction": "positive" if c >= 0 else "negative",
                    "detail": (
                        f"Strong {clbl.lower()} ({val:.0f}/100) raises readiness."
                        if c >= 0 else
                        f"Lower {clbl.lower()} ({val:.0f}/100) pulls readiness down."
                    ),
                })
            primary_xai.sort(key=lambda x: -abs(x["impact"]))

    competencies = [
        {"key": k, "label": lbl, "score": round(float(v), 1)}
        for (k, lbl), v in zip(COMPETENCY_KEYS, vec)
    ]

    # Subject mastery table derived directly from answers
    subject_mastery = []
    for sid, vals in sorted(by_subject.items()):
        avg = round(100.0 * float(np.mean(vals)), 1)
        bos = by_subject_big_o.get(sid, [])
        dom_bo = Counter(bos).most_common(1)[0][0] if bos else "N/A"
        subject_mastery.append({
            "subject_id": sid,
            "subject": subject_names.get(sid, str(sid)),
            "answers": len(vals),
            "mastery_pct": avg,
            "dominant_big_o": dom_bo,
            "status": "Strong" if avg >= 75 else "Proficient" if avg >= 55 else "Needs practice",
        })
    subject_mastery.sort(key=lambda x: -x["mastery_pct"])

    # Strengths & weaknesses directly from answers
    sorted_comp = sorted(competencies, key=lambda c: -c["score"])
    strengths = [f"{c['label']} ({c['score']:.0f}/100)" for c in sorted_comp[:2] if c["score"] >= 60]
    if subject_mastery and subject_mastery[0]["mastery_pct"] >= 65:
        strengths.append(f"Top subject: {subject_mastery[0]['subject']} ({subject_mastery[0]['mastery_pct']}%)")

    weaknesses = [f"{c['label']} ({c['score']:.0f}/100)" for c in sorted_comp[::-1][:2] if c["score"] < 72]
    if fault_counter:
        top_fault, cnt = fault_counter.most_common(1)[0]
        weaknesses.append(f"Recurring fault: {top_fault.replace('_', ' ')} ({cnt}x)")
    if subject_mastery and subject_mastery[-1]["mastery_pct"] < 65:
        weaknesses.append(f"Priority subject gap: {subject_mastery[-1]['subject']} ({subject_mastery[-1]['mastery_pct']}%)")

    avg_auth = round(float(np.mean(auth_scores)), 1) if auth_scores else 100.0
    int_risk = "high" if (high_risk_n > 0 or avg_auth < 50) else "medium" if avg_auth < 75 else "low"
    overall_idx = round(float(np.mean(vec)), 1)

    # Voice / Communication Analyzer aggregation (7th optional competency dimension)
    voice_items = [
        (sub.behavioral_signals or {}).get("voice_analysis")
        for sub in subs
        if isinstance((sub.behavioral_signals or {}).get("voice_analysis"), dict)
        and (sub.behavioral_signals or {}).get("voice_analysis", {}).get("has_voice")
    ]
    if voice_items:
        comm_score = round(float(np.mean([float(v["communication_score"]) for v in voice_items])), 1)
        comm_summary = {
            "has_voice": True,
            "voice_answers": len(voice_items),
            "communication_score": comm_score,
            "avg_filler_rate_pct": round(float(np.mean([float(v.get("filler_rate_pct") or 0) for v in voice_items])), 1),
            "avg_alignment_score": round(float(np.mean([float(v.get("code_alignment_score") or 0) for v in voice_items])), 1),
            "avg_clarity_score": round(float(np.mean([float(v.get("clarity_score") or 0) for v in voice_items])), 1),
            "detected_terms": sorted({t for v in voice_items for t in (v.get("detected_terms") or [])})[:12],
            "feedback": voice_items[-1].get("feedback", []),
        }
    else:
        comm_summary = {"has_voice": False, "voice_answers": 0, "communication_score": None}

    top_role = max(role_readiness, key=lambda r: r["readiness_pct"]) if role_readiness else None
    summary = (
        f"Classified as '{arch_name}' (overall skill index {overall_idx}/100 across {len(subs)} analyzed answers). "
        + (f"Highest role alignment: {top_role['role']} ({top_role['readiness_pct']}%)." if top_role else "")
    )

    return {
        "analyzed_answers": len(subs),
        "overall_skill_index": overall_idx,
        "competencies": competencies,
        "communication_summary": comm_summary,
        "archetype": {"name": arch_name, "description": arch_desc},
        "role_readiness": role_readiness,
        "xai_drivers": primary_xai,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "fault_distribution": [{"fault": f, "count": c} for f, c in fault_counter.most_common()],
        "complexity_distribution": [{"big_o": bo, "count": c} for bo, c in bigo_counter.most_common()],
        "dominant_approaches": [{"approach": a, "count": c} for a, c in approach_counter.most_common(4)],
        "subject_mastery": subject_mastery,
        "answers": answer_cards,
        "integrity_summary": {
            "avg_authenticity": avg_auth,
            "high_risk_count": high_risk_n,
            "risk_level": int_risk,
        },
        "summary": summary,
    }


def analyze_interview_skillset(db: Session, sess: InterviewSession) -> Dict[str, Any]:
    """Full ML analysis for a single interview session: skillset, XAI readiness, multivariate Kalman, and live co-pilot."""
    subs = db.exec(select(Submission).where(Submission.session_id == sess.id).order_by(Submission.id)).all()
    qmap = {q.id: q for q in db.exec(select(Question)).all()}
    snames = services.subject_names(db)
    beliefs = services.beliefs_view(db, sess)

    core = _analyze_submissions_core(subs, qmap, snames, beliefs=beliefs)
    mv = multivariate_kalman_session(db, sess)
    from .. import realtime
    cached = realtime.hub.get_code(f"session:{sess.id}")
    draft_code = (cached.get("code") if cached else None) or sess.live_code or ""
    live_code_ml = analyze_code_ml(draft_code) if draft_code.strip() else None
    copilot = interviewer_copilot(db, sess, core, live_code_ml)

    return {
        "session_id": sess.id,
        "candidate_name": sess.candidate_name,
        "status": sess.status,
        **core,
        "multivariate_kalman": mv,
        "live_code_ml": live_code_ml,
        "copilot": copilot,
    }


def analyze_student_skillset(db: Session, student_id: int) -> Dict[str, Any]:
    """Cross-exam ML skillset analyzer aggregating every answer submitted by a student across all sessions."""
    st = db.get(Student, student_id)
    sessions = db.exec(select(InterviewSession).where(InterviewSession.student_id == student_id).order_by(InterviewSession.started_at)).all()
    sids = [s.id for s in sessions]
    subs = db.exec(select(Submission).where(Submission.session_id.in_(sids)).order_by(Submission.id)).all() if sids else []
    qmap = {q.id: q for q in db.exec(select(Question)).all()}
    snames = services.subject_names(db)
    results = db.exec(select(ExamResult).where(ExamResult.student_id == student_id).order_by(ExamResult.completed_at)).all()

    core = _analyze_submissions_core(subs, qmap, snames)
    trend = [
        {"exam": i + 1, "course": r.course_name, "score": r.score, "ability": r.ability_score, "grade": r.grade}
        for i, r in enumerate(results)
    ]
    return {
        "student_id": student_id,
        "student_name": st.name if st else "",
        "sessions_count": len(sessions),
        "exams_completed": len(results),
        "score_trend": trend,
        **core,
    }


def interviewer_copilot(
    db: Session,
    sess: InterviewSession,
    skillset: Dict[str, Any],
    live_code_ml: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate real-time probing follow-up questions & observations for the live interviewer."""
    prompts: List[Dict[str, str]] = []
    q = db.get(Question, sess.current_question_id) if sess.current_question_id else None

    if live_code_ml and live_code_ml.get("big_o") in ("O(n^2)", "O(2^n)"):
        prompts.append({
            "category": "Complexity Optimization",
            "prompt": f"Candidate's current live draft looks {live_code_ml['big_o']} ({live_code_ml['approach_family']}). Ask how they could trade space for time (e.g., hash map or memoization) to reach O(n).",
        })
    elif live_code_ml and live_code_ml.get("big_o") in ("O(n)", "O(n log n)", "O(log n)"):
        prompts.append({
            "category": "Edge Cases & Proof",
            "prompt": f"Live draft shows {live_code_ml['big_o']} ({live_code_ml['approach_family']}). Ask the candidate to trace an empty input, single element, or duplicate values by hand.",
        })

    faults = {f["fault"] for f in skillset.get("fault_distribution", [])}
    if "off_by_one_or_edge_case" in faults:
        prompts.append({
            "category": "Edge-Case Discipline",
            "prompt": "Candidate previously hit edge-case failures. Ask them to list boundary test cases before clicking Submit.",
        })
    if "correct_but_inefficient" in faults or "time_limit" in faults:
        prompts.append({
            "category": "Scalability Probe",
            "prompt": "Ask what happens if input size scales to 10^6 elements and which line becomes the bottleneck.",
        })
    if "wrong_approach" in faults:
        prompts.append({
            "category": "Data Structure Trade-off",
            "prompt": "Ask the candidate to compare two alternative data structures before writing more code.",
        })

    int_sum = skillset.get("integrity_summary") or {}
    if int_sum.get("risk_level") in ("high", "medium"):
        prompts.append({
            "category": "Code Ownership Verification",
            "prompt": f"Behavioral telemetry flagged {int_sum['risk_level']} risk (authenticity {int_sum.get('avg_authenticity', 0)}%). Ask the candidate to explain a specific line and modify a constraint live.",
        })

    if q and q.setup_sql:
        prompts.append({
            "category": "SQL Deep Dive",
            "prompt": "Ask how the query behaves with NULL values, duplicate ties, or missing join rows (INNER vs. LEFT JOIN).",
        })

    if not prompts:
        prompts.append({
            "category": "Problem Walkthrough",
            "prompt": "Ask the candidate to state their time and space complexity and walk through one concrete example.",
        })

    return {
        "current_question": q.title if q else None,
        "suggested_followups": prompts[:4],
    }


def get_skillset_metrics() -> Dict[str, Any]:
    return _load_or_train()["metrics"]
