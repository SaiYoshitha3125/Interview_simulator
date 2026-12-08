"""Joint 2PL IRT Online Calibration (L-BFGS-B MAP estimation of both difficulty b and discrimination a)
and Item Characteristic Curve (ICC) generator."""
import math
from typing import Any, Dict, List, Tuple

import numpy as np
from scipy.optimize import minimize
from sqlmodel import Session, select

from .. import services
from ..models import BeliefState, Question, Submission


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -20.0, 20.0)))


def _estimate_ab(thetas: np.ndarray, rs: np.ndarray, a0: float, b0: float) -> Tuple[float, float]:
    """Regularized Maximum A Posteriori (MAP) estimation of 2PL (a, b) from continuous graded responses r in [0,1]."""
    def nll(params: np.ndarray) -> float:
        log_a, b = float(params[0]), float(params[1])
        a = math.exp(log_a)
        p = np.clip(_sigmoid(a * (thetas - b)), 1e-6, 1.0 - 1e-6)
        # Cross-entropy loss for continuous r in [0, 1] + Gaussian MAP priors around (a0, b0)
        ce = -float(np.sum(rs * np.log(p) + (1.0 - rs) * np.log(1.0 - p)))
        prior = 0.5 * ((b - b0) / 1.4) ** 2 + 0.5 * ((log_a - math.log(max(0.25, a0))) / 0.45) ** 2
        return ce + prior

    res = minimize(
        nll,
        x0=np.array([math.log(max(0.25, a0)), b0], dtype=float),
        bounds=[(math.log(0.25), math.log(3.5)), (-3.8, 3.8)],
        method="L-BFGS-B",
    )
    a_hat = round(float(math.exp(res.x[0])), 3)
    b_hat = round(float(res.x[1]), 3)
    return a_hat, b_hat


def compute_irt_calibration(db: Session) -> List[Dict[str, Any]]:
    """Compute joint 2PL IRT (a, b) calibration, z-score drift, and theoretical vs. empirical ICC curves."""
    s = services.get_settings(db)
    min_n = int(s.get("calibration_min_n", 5))
    subs = db.exec(select(Submission).order_by(Submission.id)).all()
    beliefs = db.exec(select(BeliefState).order_by(BeliefState.id)).all()
    snames = services.subject_names(db)

    # Reconstruct candidate ability theta BEFORE each submission from BeliefState sequence
    theta_before: Dict[int, float] = {}
    latest_mu: Dict[Tuple[str, int], float] = {}
    b_by_sub: Dict[int, List[BeliefState]] = {}
    for bs in beliefs:
        if bs.submission_id is not None:
            b_by_sub.setdefault(bs.submission_id, []).append(bs)

    for sub in subs:
        key = (sub.session_id, sub.subject_id)
        theta_before[sub.id] = latest_mu.get(key, 0.0)
        for bs in b_by_sub.get(sub.id, []):
            latest_mu[(bs.session_id, bs.subject_id)] = float(bs.mu)

    by_q: Dict[int, List[Tuple[float, float, float]]] = {}
    for sub in subs:
        delta = (sub.feature_vector or {}).get("delta")
        d_val = float(delta) if delta is not None else 0.0
        by_q.setdefault(sub.question_id, []).append((theta_before.get(sub.id, 0.0), float(sub.graded_response), d_val))

    grid = np.linspace(-3.0, 3.0, 13)
    out: List[Dict[str, Any]] = []

    for q in db.exec(select(Question).order_by(Question.subject_id, Question.difficulty)).all():
        obs = by_q.get(q.id, [])
        n = len(obs)
        thetas = np.array([x[0] for x in obs], dtype=float) if n else np.array([], dtype=float)
        rs = np.array([x[1] for x in obs], dtype=float) if n else np.array([], dtype=float)
        ds = [x[2] for x in obs]

        mean_res = float(np.mean(ds)) if n else 0.0
        sd_res = float(np.std(ds, ddof=1)) if n > 1 else 0.0
        z = mean_res / (sd_res / math.sqrt(n)) if (n > 1 and sd_res > 0) else 0.0

        a_hat, b_hat = (None, None)
        if n >= min_n:
            a_hat, b_hat = _estimate_ab(thetas, rs, float(q.discrimination), float(q.difficulty))

        # Build ICC curve points (assigned curve, fitted curve, and empirical binned pass rate)
        icc = []
        for th in grid:
            th_f = float(th)
            p_assigned = float(_sigmoid(np.array([q.discrimination * (th_f - q.difficulty)]))[0])
            p_fitted = float(_sigmoid(np.array([a_hat * (th_f - b_hat)]))[0]) if (a_hat is not None and b_hat is not None) else None
            # Empirical bin within +/- 0.5 of th
            emp = None
            if n > 0:
                mask = np.abs(thetas - th_f) <= 0.55
                if np.any(mask):
                    emp = round(float(np.mean(rs[mask])), 3)
            icc.append({
                "theta": round(th_f, 2),
                "assigned": round(p_assigned, 3),
                "calibrated": round(p_fitted, 3) if p_fitted is not None else None,
                "empirical": emp,
            })

        flag = bool(n >= min_n and (abs(z) > 2.0 or (b_hat is not None and abs(b_hat - q.difficulty) >= 0.6)))
        out.append({
            "question_id": q.id,
            "title": q.title,
            "subject": snames.get(q.subject_id, ""),
            "difficulty": q.difficulty,
            "discrimination": q.discrimination,
            "n": n,
            "mean_residual": round(mean_res, 4),
            "z": round(z, 2),
            "flag": flag,
            "suggested_difficulty": b_hat,
            "suggested_discrimination": a_hat,
            "icc": icc,
        })
    return out
