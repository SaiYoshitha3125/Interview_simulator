"""Multivariate Correlated Kalman Filter with learned cross-subject covariance matrix (Sigma)."""
import math
from typing import Any, Dict, List, Tuple

import numpy as np
from sqlmodel import Session, select

from .. import engine as irt_engine
from ..models import InterviewSession, Question, Subject, Submission

# Domain-informed prior correlations between canonical subject names
_DOMAIN_PRIORS: Dict[Tuple[str, str], float] = {
    ("Recursion", "Dynamic Programming"): 0.58,
    ("Dynamic Programming", "Graphs"): 0.45,
    ("Recursion", "Graphs"): 0.42,
    ("Arrays & Strings", "Dynamic Programming"): 0.35,
    ("Arrays & Strings", "Graphs"): 0.30,
    ("Arrays & Strings", "Strings & Text"): 0.62,
    ("Arrays & Strings", "Collections & Data Processing"): 0.55,
    ("Strings & Text", "Collections & Data Processing"): 0.52,
    ("SQL Querying", "SQL Aggregation"): 0.68,
}


def _prior_corr(name_a: str, name_b: str, same_course: bool) -> float:
    if name_a == name_b:
        return 1.0
    v = _DOMAIN_PRIORS.get((name_a, name_b)) or _DOMAIN_PRIORS.get((name_b, name_a))
    if v is not None:
        return v
    return 0.28 if same_course else 0.12


def compute_subject_covariance(db: Session) -> Dict[str, Any]:
    """Compute a positive-definite subject correlation matrix blending domain priors and empirical submissions."""
    subjects = db.exec(select(Subject).where(Subject.is_active == True).order_by(Subject.id)).all()  # noqa: E712
    k = len(subjects)
    if k == 0:
        return {"subjects": [], "subject_ids": [], "matrix": [], "empirical_sessions": 0, "blend_alpha": 0.0}

    sids = [s.id for s in subjects]
    idx_of = {s.id: i for i, s in enumerate(subjects)}
    prior = np.eye(k, dtype=float)
    for i in range(k):
        for j in range(i + 1, k):
            r = _prior_corr(subjects[i].name, subjects[j].name, subjects[i].course_id == subjects[j].course_id)
            prior[i, j] = prior[j, i] = r

    # Gather per-session average graded_response by subject for empirical correlation
    subs = db.exec(select(Submission)).all()
    by_sess: Dict[str, Dict[int, List[float]]] = {}
    for sub in subs:
        if sub.subject_id in idx_of:
            by_sess.setdefault(sub.session_id, {}).setdefault(sub.subject_id, []).append(float(sub.graded_response))

    emp = np.eye(k, dtype=float)
    pair_counts = np.zeros((k, k), dtype=int)
    for i in range(k):
        for j in range(i + 1, k):
            xs, ys = [], []
            for smap in by_sess.values():
                if sids[i] in smap and sids[j] in smap:
                    xs.append(float(np.mean(smap[sids[i]])))
                    ys.append(float(np.mean(smap[sids[j]])))
            n = len(xs)
            pair_counts[i, j] = pair_counts[j, i] = n
            if n >= 5 and np.std(xs) > 1e-6 and np.std(ys) > 1e-6:
                c = float(np.clip(np.corrcoef(xs, ys)[0, 1], -0.2, 0.85))
                emp[i, j] = emp[j, i] = c
            else:
                emp[i, j] = emp[j, i] = prior[i, j]

    n_sessions = len(by_sess)
    alpha = min(0.7, n_sessions / 40.0) if n_sessions >= 5 else 0.0
    mat = (1.0 - alpha) * prior + alpha * emp
    # Ensure strict positive definiteness via eigenvalue floor
    eigvals, eigvecs = np.linalg.eigh(mat)
    eigvals = np.maximum(eigvals, 0.05)
    mat = eigvecs @ np.diag(eigvals) @ eigvecs.T
    d = np.sqrt(np.diag(mat))
    mat = mat / np.outer(d, d)
    np.fill_diagonal(mat, 1.0)

    return {
        "subjects": [s.name for s in subjects],
        "subject_ids": sids,
        "matrix": [[round(float(mat[i, j]), 3) for j in range(k)] for i in range(k)],
        "empirical_sessions": n_sessions,
        "blend_alpha": round(alpha, 3),
    }


def learned_secondary_couplings(db: Session, subject_id: int, allowed_ids: List[int], threshold: float = 0.25) -> List[Dict[str, Any]]:
    """Return learned cross-subject covariance couplings (subject_id, lambda) for live Kalman propagation."""
    cov = compute_subject_covariance(db)
    sids = cov["subject_ids"]
    if subject_id not in sids:
        return []
    i = sids.index(subject_id)
    out = []
    for j, other_id in enumerate(sids):
        if other_id == subject_id or other_id not in allowed_ids:
            continue
        rho = float(cov["matrix"][i][j])
        if rho >= threshold:
            # Scale coupling conservatively so secondary information helps without over-confiding
            out.append({"subject_id": other_id, "lambda": round(rho * 0.45, 3)})
    return out


def multivariate_kalman_session(db: Session, sess: InterviewSession) -> Dict[str, Any]:
    """Run full Multivariate Extended Kalman Filter over a session's submissions and compare uncertainty vs. 1D."""
    cov = compute_subject_covariance(db)
    sids_all = cov["subject_ids"]
    names_all = cov["subjects"]
    sess_sids = sorted(int(k) for k in (sess.weights or {}).keys() if int(k) in sids_all)
    if not sess_sids:
        return {"subjects": [], "uncertainty_reduction_pct": 0.0, "correlation_matrix": []}

    k = len(sess_sids)
    sub_idx = [sids_all.index(sid) for sid in sess_sids]
    s = sess.settings_snapshot or {}
    prior_mu = float(s.get("prior_mu", 0.0))
    prior_s2 = float(s.get("prior_sigma", 1.0)) ** 2
    R0 = float(s.get("R0", 0.08))
    smin = float(s.get("sigma_min", 0.15))

    corr = np.array([[cov["matrix"][i][j] for j in sub_idx] for i in sub_idx], dtype=float)
    mu_mv = np.full(k, prior_mu, dtype=float)
    Sigma = corr * prior_s2

    # Independent 1D baseline for comparison
    mu_1d = np.full(k, prior_mu, dtype=float)
    var_1d = np.full(k, prior_s2, dtype=float)

    subs = db.exec(select(Submission).where(Submission.session_id == sess.id).order_by(Submission.id)).all()
    qmap = {q.id: q for q in db.exec(select(Question)).all()}
    local_idx = {sid: i for i, sid in enumerate(sess_sids)}
    counts = {sid: 0 for sid in sess_sids}

    for sub in subs:
        if sub.subject_id not in local_idx:
            continue
        i = local_idx[sub.subject_id]
        counts[sub.subject_id] += 1
        q = qmap.get(sub.question_id)
        a = float(q.discrimination) if q else 1.0
        b = float(q.difficulty) if q else 0.0
        r = float(sub.graded_response)
        omega = max(1e-6, float(sub.omega))
        R = R0 / omega

        # 1D update
        m1, v1, _ = irt_engine.kalman_update(mu_1d[i], var_1d[i], a, b, r, omega, R0, smin)
        mu_1d[i], var_1d[i] = m1, v1

        # Multivariate update
        P = irt_engine.logistic(a * (mu_mv[i] - b))
        H_val = a * P * (1.0 - P)
        h = np.zeros(k, dtype=float)
        h[i] = H_val
        denom = float(h @ Sigma @ h) + R
        K_vec = (Sigma @ h) / denom
        mu_mv = mu_mv + K_vec * (r - P)
        Sigma = Sigma - np.outer(K_vec, h @ Sigma)
        # Floor diagonal variances at smin^2 while preserving symmetry
        Sigma = 0.5 * (Sigma + Sigma.T)
        for d in range(k):
            if Sigma[d, d] < smin ** 2:
                Sigma[d, d] = smin ** 2

    rows = []
    for i, sid in enumerate(sess_sids):
        sigma_mv = math.sqrt(max(smin ** 2, float(Sigma[i, i])))
        sigma_1d = math.sqrt(max(smin ** 2, float(var_1d[i])))
        pct_mv = round(100.0 * irt_engine.logistic(float(mu_mv[i])), 1)
        rows.append({
            "subject_id": sid,
            "subject": names_all[sub_idx[i]],
            "n": counts[sid],
            "mu_mv": round(float(mu_mv[i]), 3),
            "sigma_mv": round(sigma_mv, 3),
            "sigma_1d": round(sigma_1d, 3),
            "pct_mv": pct_mv,
            "uncertainty_saved_pct": round(100.0 * max(0.0, (sigma_1d - sigma_mv) / max(1e-6, sigma_1d)), 1),
        })

    avg_1d = float(np.mean([r["sigma_1d"] for r in rows])) if rows else 1.0
    avg_mv = float(np.mean([r["sigma_mv"] for r in rows])) if rows else 1.0
    overall_saved = round(100.0 * max(0.0, (avg_1d - avg_mv) / max(1e-6, avg_1d)), 1)

    return {
        "subjects": rows,
        "uncertainty_reduction_pct": overall_saved,
        "correlation_matrix": [[round(float(corr[i, j]), 2) for j in range(k)] for i in range(k)],
        "subject_labels": [names_all[i] for i in sub_idx],
    }
