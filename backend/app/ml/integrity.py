"""ML Behavioral Integrity & Keystroke Anomaly Detector (IsolationForest + Calibrated LogisticRegression)."""
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ..config import DATA_DIR

INTEGRITY_FEATURES = [
    "paste_ratio",
    "paste_events",
    "edits_per_char",
    "backspace_ratio",
    "focus_losses",
    "max_pause_s",
    "runs_before_submit",
    "chars_per_sec",
    "time_to_first_edit_s",
]

_MODEL_CACHE: Optional[Dict[str, Any]] = None
_MODEL_VERSION = 1


def extract_integrity_features(telemetry: Dict[str, Any], code_len: int) -> Dict[str, float]:
    t = telemetry or {}
    clen = max(1, int(code_len or 0))
    dur = max(1.0, float(t.get("duration_s") or 1.0))
    edits = float(t.get("edit_count") or 0)
    pasted = float(t.get("paste_chars") or 0)
    pevents = float(t.get("paste_events") or 0)
    blurs = float(t.get("focus_losses") or 0)
    max_pause = float(t.get("pause_ms_max") or 0) / 1000.0
    runs = float(t.get("runs_before_submit") or 0)
    backspaces = float(t.get("backspace_count") or 0)
    ttfe = float(t.get("time_to_first_edit_s") or min(dur, 5.0))

    return {
        "paste_ratio": round(min(1.5, pasted / clen), 4),
        "paste_events": round(pevents, 2),
        "edits_per_char": round(min(4.0, edits / clen), 4),
        "backspace_ratio": round(min(1.0, backspaces / max(1.0, edits)), 4),
        "focus_losses": round(blurs, 2),
        "max_pause_s": round(min(300.0, max_pause), 2),
        "runs_before_submit": round(runs, 2),
        "chars_per_sec": round(min(40.0, clen / dur), 3),
        "time_to_first_edit_s": round(min(180.0, ttfe), 2),
    }


def _generate_integrity_dataset() -> Tuple[np.ndarray, np.ndarray]:
    """Synthetic labeled normal-coding vs. paste/tab-switch anomaly distributions."""
    rng = np.random.default_rng(101)
    rows: List[List[float]] = []
    labels: List[int] = []  # 1 = authentic, 0 = anomalous/suspicious

    # Authentic candidates (320 samples): steady edits, natural backspaces, test runs, low paste ratio
    for _ in range(320):
        rows.append([
            float(rng.uniform(0.0, 0.25)),       # paste_ratio
            float(rng.choice([0, 0, 0, 1])),     # paste_events
            float(rng.uniform(0.55, 1.8)),       # edits_per_char
            float(rng.uniform(0.08, 0.35)),      # backspace_ratio
            float(rng.choice([0, 0, 1, 1, 2])),  # focus_losses
            float(rng.uniform(2.0, 35.0)),       # max_pause_s
            float(rng.integers(1, 6)),           # runs_before_submit
            float(rng.uniform(0.4, 3.2)),        # chars_per_sec
            float(rng.uniform(2.0, 25.0)),       # time_to_first_edit_s
        ])
        labels.append(1)

    # Suspicious bulk paste / tab-switching / zero-revision transcription (140 samples)
    for _ in range(90):
        # Bulk paste
        rows.append([
            float(rng.uniform(0.65, 1.05)),
            float(rng.integers(1, 4)),
            float(rng.uniform(0.01, 0.18)),
            float(rng.uniform(0.0, 0.04)),
            float(rng.integers(1, 7)),
            float(rng.uniform(15.0, 95.0)),
            float(rng.choice([0, 0, 1])),
            float(rng.uniform(6.0, 30.0)),
            float(rng.uniform(15.0, 90.0)),
        ])
        labels.append(0)
    for _ in range(50):
        # Slow transcription / heavy tab switching with zero revisions & zero test runs
        rows.append([
            float(rng.uniform(0.0, 0.35)),
            float(rng.choice([0, 1])),
            float(rng.uniform(0.25, 0.95)),
            float(rng.uniform(0.0, 0.02)),
            float(rng.integers(5, 14)),
            float(rng.uniform(20.0, 110.0)),
            0.0,
            float(rng.uniform(3.5, 12.0)),
            float(rng.uniform(30.0, 120.0)),
        ])
        labels.append(0)

    return np.array(rows, dtype=float), np.array(labels, dtype=int)


def _load_or_train() -> Dict[str, Any]:
    global _MODEL_CACHE
    if _MODEL_CACHE is not None:
        return _MODEL_CACHE
    model_path = Path(DATA_DIR) / "ml_integrity.joblib"
    if model_path.exists():
        try:
            bundle = joblib.load(model_path)
            if bundle.get("version") == _MODEL_VERSION:
                _MODEL_CACHE = bundle
                return bundle
        except Exception:
            pass

    X, y = _generate_integrity_dataset()
    clf = Pipeline([("scaler", StandardScaler()), ("lr", LogisticRegression(C=1.0, max_iter=500, random_state=42))])
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    roc = float(np.mean(cross_val_score(clf, X, y, cv=cv, scoring="roc_auc")))
    f1 = float(np.mean(cross_val_score(clf, X, y, cv=cv, scoring="f1")))
    clf.fit(X, y)

    X_normal = X[y == 1]
    iso = Pipeline([("scaler", StandardScaler()), ("iso", IsolationForest(n_estimators=100, contamination=0.1, random_state=42))])
    iso.fit(X_normal)

    coefs = clf.named_steps["lr"].coef_[0]
    weights = sorted(
        [{"feature": name, "weight": round(float(w), 4)} for name, w in zip(INTEGRITY_FEATURES, coefs)],
        key=lambda x: -abs(x["weight"]),
    )

    bundle = {
        "version": _MODEL_VERSION,
        "clf": clf,
        "iso": iso,
        "metrics": {
            "model": "IsolationForest + Calibrated LogisticRegression",
            "samples": int(len(X)),
            "cv_roc_auc": round(roc, 4),
            "cv_f1": round(f1, 4),
            "feature_weights": weights,
        },
    }
    try:
        joblib.dump(bundle, model_path)
    except Exception:
        pass
    _MODEL_CACHE = bundle
    return bundle


def analyze_integrity_ml(telemetry: Dict[str, Any], code_len: int, omega_min: float = 0.25) -> Dict[str, Any]:
    """Compute ML authenticity score (0-100), risk level, explainable drivers, and reliability omega_ml."""
    t = telemetry or {}
    # If telemetry was not sent at all (e.g., programmatic/API tests), remain neutral/authentic
    has_signal = any(t.get(k) for k in ("duration_s", "edit_count", "paste_chars", "focus_losses", "runs_before_submit"))
    feats = extract_integrity_features(t, code_len)
    if not has_signal or code_len <= 10:
        return {
            "authenticity_score": 95.0,
            "risk_level": "low",
            "anomaly_flag": False,
            "omega_ml": 1.0,
            "reasons": ["Normal coding telemetry."],
            "features": feats,
        }

    bundle = _load_or_train()
    x = np.array([[feats[k] for k in INTEGRITY_FEATURES]], dtype=float)
    prob_auth = float(bundle["clf"].predict_proba(x)[0][1])
    iso_score = float(bundle["iso"].decision_function(x)[0])  # >0 inlier, <0 outlier
    iso_norm = float(np.clip(0.5 + iso_score * 2.5, 0.0, 1.0))

    # Blend supervised probability (75%) and unsupervised IsolationForest normality (25%)
    score = round(100.0 * (0.75 * prob_auth + 0.25 * iso_norm), 1)
    reasons: List[str] = []
    if feats["paste_ratio"] >= 0.6:
        reasons.append(f"High paste ratio ({int(feats['paste_ratio'] * 100)}% of submission pasted).")
    if feats["edits_per_char"] < 0.25 and code_len > 40:
        reasons.append("Very few incremental keystrokes relative to code length.")
    if feats["focus_losses"] >= 4:
        reasons.append(f"Frequent window focus losses ({int(feats['focus_losses'])} tab/window switches).")
    if feats["chars_per_sec"] >= 6.0 and code_len > 60:
        reasons.append(f"Unusually fast burst entry ({feats['chars_per_sec']} chars/s).")
    if feats["runs_before_submit"] == 0 and code_len > 80 and feats["paste_ratio"] > 0.35:
        reasons.append("Submitted lengthy code without running tests first.")

    # Browser proctoring signals (fullscreen exits, tab visibility switches, webcam presence)
    fs_exits = int(t.get("fullscreen_exits") or 0)
    vis_sw = int(t.get("visibility_switches") or 0)
    cam_pct = t.get("webcam_presence_pct")
    if fs_exits >= 2:
        score = max(5.0, round(score - min(22.0, fs_exits * 7.0), 1))
        reasons.append(f"Exited proctored fullscreen mode {fs_exits} time(s).")
    if vis_sw >= 3:
        score = max(5.0, round(score - min(18.0, vis_sw * 4.5), 1))
        reasons.append(f"Switched browser tab/window {vis_sw} time(s) during this question.")
    if cam_pct is not None and float(cam_pct) < 60.0:
        score = max(5.0, round(score - 15.0, 1))
        reasons.append(f"Low webcam presence recorded ({float(cam_pct):.0f}%).")

    if not reasons:
        reasons.append("Steady incremental editing and natural debugging cadence.")

    if score < 45.0:
        risk = "high"
    elif score < 72.0:
        risk = "medium"
    else:
        risk = "low"

    # Map authenticity smoothly into [omega_min, 1.0]
    omega_ml = round(float(np.clip(omega_min + (1.0 - omega_min) * (score / 100.0), omega_min, 1.0)), 3)
    return {
        "authenticity_score": score,
        "risk_level": risk,
        "anomaly_flag": bool(risk == "high"),
        "omega_ml": omega_ml,
        "reasons": reasons,
        "features": feats,
    }


def get_integrity_metrics() -> Dict[str, Any]:
    return _load_or_train()["metrics"]
