"""Reliability-weighted extended-Kalman belief filter and variance-reduction item selector (paper Section IV)."""
import math
import random
from typing import Any, Dict, List, Optional, Tuple


def logistic(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def kalman_update(mu: float, s2: float, a: float, b: float, r: float, omega: float, R0: float, smin: float,
                  lam: float = 1.0) -> Tuple[float, float, Dict[str, float]]:
    P = logistic(a * (mu - b))
    H = a * P * (1 - P)
    R = R0 / (max(omega, 1e-6) * max(lam, 1e-6))
    K = s2 * H / (H * H * s2 + R)
    mu2 = mu + K * (r - P)
    s22 = max((1 - K * H) * s2, smin ** 2)
    return mu2, s22, {"P": P, "H": H, "K": K, "delta": r - P}


def expected_variance_reduction(mu: float, s2: float, a: float, b: float, R0: float) -> float:
    P = logistic(a * (mu - b))
    H = a * P * (1 - P)
    return s2 * s2 * H * H / (H * H * s2 + R0)


def select_next(beliefs: Dict[int, Tuple[float, float]], weights: Dict[int, float], names: Dict[int, str],
                pool: Dict[int, List[Dict[str, Any]]], exposure: Dict[int, float], s: Dict[str, Any],
                seed: str) -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """pool: subject_id -> unadministered active questions. Returns (question, rationale) or None."""
    subjects = [k for k, qs in pool.items() if qs and weights.get(k, 1.0) > 0]
    if not subjects:
        return None
    target = max(sorted(subjects), key=lambda k: weights.get(k, 1.0) * beliefs[k][1])
    mu, s2 = beliefs[target]
    scored = []
    for q in pool[target]:
        dv = expected_variance_reduction(mu, s2, q["discrimination"], q["difficulty"], float(s["R0"]))
        scored.append((dv * (1 - exposure.get(q["id"], 0.0)), dv, q))
    scored.sort(key=lambda x: (-x[0], x[2]["id"]))
    top = scored[: max(1, int(s["m_random"]))]
    chosen = random.Random(seed).choice(top)[2]
    rationale = {
        "rule": "variance_reduction_v1", "target_subject_id": target, "target_subject": names[target],
        "candidate_subjects": {str(k): {"weight": weights.get(k, 1.0), "sigma": round(math.sqrt(beliefs[k][1]), 12)} for k in subjects},
        "top": [{"question_id": x[2]["id"], "title": x[2]["title"], "score": round(x[0], 12)} for x in top],
        "chosen_question_id": chosen["id"],
        "text": (f"Next question targets {names[target]} (uncertainty σ = {math.sqrt(s2):.2f}, weight "
                 f"{weights.get(target, 1.0):g}); it was chosen to reduce that uncertainty the most."),
    }
    return chosen, rationale


def should_stop(beliefs: Dict[int, Tuple[float, float]], weights: Dict[int, float], n_done: int, n_max: int,
                sigma_stop: float, has_pool: bool) -> Optional[str]:
    if n_done >= n_max:
        return "question limit reached"
    if not has_pool:
        return "question bank exhausted"
    active = [k for k in beliefs if weights.get(k, 1.0) > 0]
    if active and all(math.sqrt(beliefs[k][1]) <= sigma_stop for k in active):
        return "target confidence reached"
    return None


def skill_summary(mu: float, sigma: float, n: int) -> Dict[str, Any]:
    pct = 100 * logistic(mu)
    lo, hi = 100 * logistic(mu - 1.96 * sigma), 100 * logistic(mu + 1.96 * sigma)
    if n == 0:
        conf = "not assessed"
    elif sigma <= 0.45:
        conf = "high confidence"
    elif sigma <= 0.7:
        conf = "moderate confidence"
    else:
        conf = "weak signal"
    level = "strong" if pct >= 75 else "proficient" if pct >= 55 else "developing" if pct >= 35 else "needs work"
    return {"mu": mu, "sigma": sigma, "pct": round(pct, 1), "ci_low": round(lo, 1), "ci_high": round(hi, 1),
            "confidence": conf, "level": level if n else "not assessed", "n": n}
