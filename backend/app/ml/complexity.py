"""ML Big-O Time-Complexity Classifier (RandomForest) & Code Quality Regressor (GradientBoosting)."""
import ast
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor, RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_score

from ..config import DATA_DIR

BIG_O_CLASSES = ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n^2)", "O(2^n)"]
BIG_O_RANK = {c: i for i, c in enumerate(BIG_O_CLASSES)}

FEATURE_NAMES = [
    "loop_depth",
    "loop_count",
    "comp_count",
    "has_recursion",
    "recursive_calls",
    "has_memo",
    "uses_sort",
    "uses_halving",
    "uses_hash_ds",
    "uses_queue_heap",
    "cyclomatic",
    "stmt_count",
    "func_count",
    "code_lines",
    "avg_runtime_ms",
    "runtime_ratio",
]

_LOOPS = (ast.For, ast.While, ast.AsyncFor)
_COMPS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_BRANCHES = (ast.If, ast.For, ast.While, ast.AsyncFor, ast.ExceptHandler, ast.IfExp)
_MODEL_CACHE: Optional[Dict[str, Any]] = None
_MODEL_VERSION = 3


def _max_loop_depth(node: ast.AST) -> int:
    best = max((_max_loop_depth(c) for c in ast.iter_child_nodes(node)), default=0)
    if isinstance(node, _LOOPS):
        return best + 1
    if isinstance(node, _COMPS):
        return best + len(node.generators)
    return best


def extract_code_features(code: str, test_results: Optional[List[Dict[str, Any]]] = None) -> Dict[str, float]:
    """Extract 16 static AST + empirical runtime features from candidate code."""
    lines = [ln for ln in (code or "").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    runtimes = [float(t.get("runtime_ms") or 0.0) for t in (test_results or []) if t.get("runtime_ms") is not None]
    avg_rt = float(np.mean(runtimes)) if runtimes else 0.5
    max_rt = float(max(runtimes)) if runtimes else 0.5
    min_rt = max(0.05, float(min(runtimes)) if runtimes else 0.2)
    rt_ratio = min(50.0, max_rt / min_rt)

    base = {k: 0.0 for k in FEATURE_NAMES}
    base["code_lines"] = float(len(lines))
    base["avg_runtime_ms"] = round(avg_rt, 3)
    base["runtime_ratio"] = round(rt_ratio, 3)

    if not code or not code.strip():
        return base
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return base

    loop_count = 0
    comp_count = 0
    func_count = 0
    cyclomatic = 1
    stmt_count = 0
    has_recursion = 0
    recursive_calls = 0
    has_memo = 0
    uses_sort = 0
    uses_halving = 0
    uses_hash_ds = 0
    uses_queue_heap = 0

    for node in ast.walk(tree):
        if isinstance(node, ast.stmt):
            stmt_count += 1
        if isinstance(node, _LOOPS):
            loop_count += 1
        if isinstance(node, _COMPS):
            comp_count += 1
        if isinstance(node, _BRANCHES):
            cyclomatic += 1
        if isinstance(node, (ast.Dict, ast.Set, ast.DictComp, ast.SetComp)):
            uses_hash_ds = 1
        if isinstance(node, ast.Name):
            low = node.id.lower()
            if low in ("dict", "set", "defaultdict", "counter", "seen", "memo", "cache"):
                uses_hash_ds = 1
            if low in ("memo", "cache", "dp", "lru_cache"):
                has_memo = 1
            if low in ("deque", "heapq", "heappush", "heappop"):
                uses_queue_heap = 1
            if low == "sorted":
                uses_sort = 1
        if isinstance(node, ast.Attribute):
            if node.attr == "sort":
                uses_sort = 1
            if node.attr in ("heappush", "heappop", "popleft", "appendleft"):
                uses_queue_heap = 1
            if node.attr in ("lru_cache", "cache"):
                has_memo = 1
        if isinstance(node, (ast.BinOp, ast.AugAssign)):
            if isinstance(node.op, (ast.FloorDiv, ast.RShift)):
                rhs = node.right if isinstance(node, ast.BinOp) else node.value
                if isinstance(rhs, ast.Constant) and rhs.value in (2, 1):
                    uses_halving = 1
        if isinstance(node, ast.FunctionDef):
            func_count += 1
            for dec in node.decorator_list:
                if "cache" in ast.dump(dec).lower():
                    has_memo = 1
            self_calls = sum(
                1 for n in ast.walk(node)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == node.name
            )
            if self_calls > 0:
                has_recursion = 1
                recursive_calls = max(recursive_calls, self_calls)

    # Check if SQL query is embedded inside execute(...)
    low_code = code.lower()
    if "select " in low_code and ("from " in low_code or "execute" in low_code):
        if "join " in low_code or "group by" in low_code or "order by" in low_code:
            uses_sort = max(uses_sort, 1 if "order by" in low_code else 0)
            uses_hash_ds = max(uses_hash_ds, 1 if ("join " in low_code or "group by" in low_code) else 0)

    base.update({
        "loop_depth": float(_max_loop_depth(tree)),
        "loop_count": float(loop_count),
        "comp_count": float(comp_count),
        "has_recursion": float(has_recursion),
        "recursive_calls": float(recursive_calls),
        "has_memo": float(has_memo),
        "uses_sort": float(uses_sort),
        "uses_halving": float(uses_halving),
        "uses_hash_ds": float(uses_hash_ds),
        "uses_queue_heap": float(uses_queue_heap),
        "cyclomatic": float(cyclomatic),
        "stmt_count": float(stmt_count),
        "func_count": float(func_count),
    })
    return base


def _generate_training_data() -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate a curated, reproducible multi-regime dataset covering all 6 Big-O complexity classes and quality scores."""
    rng = np.random.default_rng(42)
    X_rows: List[List[float]] = []
    y_cls: List[int] = []
    y_qual: List[float] = []

    def add(n: int, cls_idx: int, fn):
        for _ in range(n):
            f = fn()
            vec = [float(f[k]) for k in FEATURE_NAMES]
            X_rows.append(vec)
            y_cls.append(cls_idx)
            # Ground-truth maintainability/quality score (0-100):
            # rewards clean modularity, low cyclomatic complexity, memoization/hash usage, moderate length
            q = 86.0
            q -= max(0.0, f["loop_depth"] - 1.0) * 8.0
            q -= max(0.0, f["cyclomatic"] - 6.0) * 2.2
            q -= max(0.0, f["code_lines"] - 28.0) * 0.5
            q -= 14.0 if (f["has_recursion"] and f["recursive_calls"] >= 2 and not f["has_memo"]) else 0.0
            q += 6.0 if (f["uses_hash_ds"] or f["uses_queue_heap"] or f["has_memo"]) else 0.0
            q += 4.0 if (1 <= f["func_count"] <= 3 and 4 <= f["code_lines"] <= 24) else 0.0
            q -= 18.0 if f["code_lines"] <= 2 else 0.0
            q += float(rng.normal(0.0, 2.5))
            y_qual.append(float(np.clip(q, 15.0, 99.0)))

    # 0: O(1) — no loops, no recursion, no sort
    add(90, 0, lambda: {
        "loop_depth": 0, "loop_count": 0, "comp_count": 0, "has_recursion": 0, "recursive_calls": 0,
        "has_memo": 0, "uses_sort": 0, "uses_halving": int(rng.random() < 0.15), "uses_hash_ds": int(rng.random() < 0.4),
        "uses_queue_heap": 0, "cyclomatic": int(rng.integers(1, 5)), "stmt_count": int(rng.integers(2, 10)),
        "func_count": 1, "code_lines": int(rng.integers(2, 10)),
        "avg_runtime_ms": float(rng.uniform(0.05, 0.8)), "runtime_ratio": float(rng.uniform(1.0, 2.0)),
    })

    # 1: O(log n) — single loop or single recursion with halving (binary search / fast pow)
    add(90, 1, lambda: {
        "loop_depth": int(rng.choice([0, 1], p=[0.25, 0.75])),
        "loop_count": int(rng.choice([0, 1], p=[0.25, 0.75])),
        "comp_count": 0,
        "has_recursion": int(rng.random() < 0.35),
        "recursive_calls": int(rng.choice([0, 1], p=[0.65, 0.35])),
        "has_memo": 0, "uses_sort": 0, "uses_halving": 1, "uses_hash_ds": 0, "uses_queue_heap": 0,
        "cyclomatic": int(rng.integers(3, 8)), "stmt_count": int(rng.integers(6, 16)),
        "func_count": 1, "code_lines": int(rng.integers(6, 16)),
        "avg_runtime_ms": float(rng.uniform(0.08, 1.4)), "runtime_ratio": float(rng.uniform(1.0, 2.8)),
    })

    # 2: O(n) — single loop/comp or linear recursion or memoized recursion
    def _gen_on():
        rec = int(rng.random() < 0.3)
        memo = 1 if (rec and rng.random() < 0.55) else int(rng.random() < 0.15)
        rcalls = int(rng.choice([1, 2])) if (rec and memo) else (1 if rec else 0)
        ld = 0 if (rec and rng.random() < 0.7) else 1
        return {
            "loop_depth": ld, "loop_count": int(rng.integers(1, 3)) if ld else 0,
            "comp_count": int(rng.integers(0, 2)), "has_recursion": rec, "recursive_calls": rcalls,
            "has_memo": memo, "uses_sort": 0, "uses_halving": 0,
            "uses_hash_ds": int(rng.random() < 0.65), "uses_queue_heap": int(rng.random() < 0.25),
            "cyclomatic": int(rng.integers(2, 9)), "stmt_count": int(rng.integers(5, 22)),
            "func_count": int(rng.choice([1, 2], p=[0.8, 0.2])), "code_lines": int(rng.integers(5, 24)),
            "avg_runtime_ms": float(rng.uniform(0.2, 6.0)), "runtime_ratio": float(rng.uniform(1.5, 9.0)),
        }
    add(120, 2, _gen_on)

    # 3: O(n log n) — sorting (including concise sorted()/sort()) or heap inside single loop
    def _gen_nlogn():
        concise_sort = rng.random() < 0.35
        if concise_sort:
            return {
                "loop_depth": 0, "loop_count": 0, "comp_count": int(rng.random() < 0.2),
                "has_recursion": 0, "recursive_calls": 0, "has_memo": 0,
                "uses_sort": 1, "uses_halving": 0, "uses_hash_ds": int(rng.random() < 0.2),
                "uses_queue_heap": 0, "cyclomatic": int(rng.integers(1, 4)),
                "stmt_count": int(rng.integers(2, 8)), "func_count": 1,
                "code_lines": int(rng.integers(2, 8)),
                "avg_runtime_ms": float(rng.uniform(0.15, 6.0)), "runtime_ratio": float(rng.uniform(1.0, 8.0)),
            }
        return {
            "loop_depth": int(rng.choice([0, 1], p=[0.25, 0.75])),
            "loop_count": int(rng.integers(0, 3)), "comp_count": int(rng.integers(0, 2)),
            "has_recursion": int(rng.random() < 0.15), "recursive_calls": int(rng.random() < 0.15),
            "has_memo": 0,
            "uses_sort": int(rng.choice([1, 0], p=[0.8, 0.2])),
            "uses_halving": int(rng.random() < 0.15),
            "uses_hash_ds": int(rng.random() < 0.35),
            "uses_queue_heap": int(rng.choice([1, 0], p=[0.4, 0.6])),
            "cyclomatic": int(rng.integers(2, 9)), "stmt_count": int(rng.integers(5, 24)),
            "func_count": int(rng.choice([1, 2], p=[0.8, 0.2])), "code_lines": int(rng.integers(5, 24)),
            "avg_runtime_ms": float(rng.uniform(0.4, 14.0)), "runtime_ratio": float(rng.uniform(1.5, 14.0)),
        }
    add(120, 3, _gen_nlogn)

    # 4: O(n^2) — nested loops (depth >= 2), both measured and live-draft (static)
    add(110, 4, lambda: {
        "loop_depth": int(rng.choice([2, 3], p=[0.82, 0.18])),
        "loop_count": int(rng.integers(2, 5)), "comp_count": int(rng.integers(0, 2)),
        "has_recursion": 0, "recursive_calls": 0, "has_memo": int(rng.random() < 0.2),
        "uses_sort": int(rng.random() < 0.15), "uses_halving": 0,
        "uses_hash_ds": int(rng.random() < 0.25), "uses_queue_heap": 0,
        "cyclomatic": int(rng.integers(3, 12)), "stmt_count": int(rng.integers(5, 28)),
        "func_count": int(rng.choice([1, 2], p=[0.85, 0.15])), "code_lines": int(rng.integers(4, 30)),
        "avg_runtime_ms": float(rng.uniform(0.3, 45.0)), "runtime_ratio": float(rng.uniform(1.0, 35.0)),
    })

    # 5: O(2^n) — unmemoized branching recursion (2+ recursive calls, no memo), both measured and concise static drafts
    add(110, 5, lambda: {
        "loop_depth": int(rng.choice([0, 1], p=[0.7, 0.3])),
        "loop_count": int(rng.choice([0, 1], p=[0.7, 0.3])),
        "comp_count": 0, "has_recursion": 1, "recursive_calls": int(rng.integers(2, 4)),
        "has_memo": 0, "uses_sort": 0, "uses_halving": 0, "uses_hash_ds": 0, "uses_queue_heap": 0,
        "cyclomatic": int(rng.integers(2, 9)), "stmt_count": int(rng.integers(3, 18)),
        "func_count": int(rng.choice([1, 2], p=[0.7, 0.3])), "code_lines": int(rng.integers(3, 20)),
        "avg_runtime_ms": float(rng.uniform(0.2, 2.0) if rng.random() < 0.45 else rng.uniform(10.0, 450.0)),
        "runtime_ratio": float(rng.uniform(1.0, 3.0) if rng.random() < 0.45 else rng.uniform(8.0, 50.0)),
    })

    return np.array(X_rows, dtype=float), np.array(y_cls, dtype=int), np.array(y_qual, dtype=float)


def _load_or_train() -> Dict[str, Any]:
    global _MODEL_CACHE
    if _MODEL_CACHE is not None:
        return _MODEL_CACHE
    model_path = Path(DATA_DIR) / "ml_complexity.joblib"
    if model_path.exists():
        try:
            bundle = joblib.load(model_path)
            if bundle.get("version") == _MODEL_VERSION:
                _MODEL_CACHE = bundle
                return bundle
        except Exception:
            pass

    X, y_cls, y_qual = _generate_training_data()
    clf = RandomForestClassifier(n_estimators=120, max_depth=12, random_state=42)
    reg = GradientBoostingRegressor(n_estimators=90, max_depth=4, random_state=42)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    acc = float(np.mean(cross_val_score(clf, X, y_cls, cv=cv, scoring="accuracy")))
    f1 = float(np.mean(cross_val_score(clf, X, y_cls, cv=cv, scoring="f1_macro")))
    r2 = float(np.mean(cross_val_score(reg, X, y_qual, cv=5, scoring="r2")))

    clf.fit(X, y_cls)
    reg.fit(X, y_qual)

    importances = sorted(
        [{"feature": name, "importance": round(float(imp), 4)} for name, imp in zip(FEATURE_NAMES, clf.feature_importances_)],
        key=lambda x: -x["importance"],
    )
    bundle = {
        "version": _MODEL_VERSION,
        "clf": clf,
        "reg": reg,
        "metrics": {
            "model": "RandomForestClassifier + GradientBoostingRegressor",
            "samples": int(len(X)),
            "cv_accuracy": round(acc, 4),
            "cv_macro_f1": round(f1, 4),
            "quality_cv_r2": round(r2, 4),
            "classes": BIG_O_CLASSES,
            "feature_importances": importances[:8],
        },
    }
    try:
        joblib.dump(bundle, model_path)
    except Exception:
        pass
    _MODEL_CACHE = bundle
    return bundle


def _infer_approach_family(f: Dict[str, float], big_o: str) -> str:
    if f["has_recursion"] and f["has_memo"]:
        return "Memoized Recursion / Top-Down DP"
    if f["has_recursion"] and f["recursive_calls"] >= 2:
        return "Branching Recursion / Backtracking"
    if f["has_recursion"]:
        return "Linear / Divide-and-Conquer Recursion"
    if f["uses_halving"]:
        return "Binary Search / Logarithmic Reduction"
    if f["uses_queue_heap"]:
        return "Graph / Priority-Queue Traversal"
    if f["uses_sort"]:
        return "Sorting-Based Approach"
    if f["uses_hash_ds"] and f["loop_depth"] <= 1:
        return "Hash-Table / Set Single-Pass"
    if f["loop_depth"] >= 2:
        return "Nested Iteration / Tabulation"
    if f["loop_depth"] == 1:
        return "Linear Scan / Two-Pointer"
    return "Direct Formula / Constant-Time" if big_o == "O(1)" else "Imperative Procedural"


def analyze_code_ml(code: str, test_results: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Predict Big-O complexity class, probabilities, approach family, and code quality (0-100)."""
    feats = extract_code_features(code, test_results)
    if not code or not code.strip():
        return {
            "big_o": "N/A",
            "big_o_confidence": 0.0,
            "big_o_probs": {},
            "complexity_rank": -1,
            "quality_score": 0.0,
            "approach_family": "Blank Submission",
            "features": feats,
        }
    try:
        ast.parse(code)
    except SyntaxError:
        return {
            "big_o": "N/A",
            "big_o_confidence": 0.0,
            "big_o_probs": {},
            "complexity_rank": -1,
            "quality_score": 10.0,
            "approach_family": "Syntax Error",
            "features": feats,
        }

    bundle = _load_or_train()
    x = np.array([[feats[k] for k in FEATURE_NAMES]], dtype=float)
    probs = bundle["clf"].predict_proba(x)[0]
    best_idx = int(np.argmax(probs))
    big_o = BIG_O_CLASSES[best_idx]
    qual = float(np.clip(bundle["reg"].predict(x)[0], 0.0, 100.0))

    return {
        "big_o": big_o,
        "big_o_confidence": round(float(probs[best_idx]), 3),
        "big_o_probs": {c: round(float(p), 3) for c, p in zip(BIG_O_CLASSES, probs)},
        "complexity_rank": BIG_O_RANK[big_o],
        "quality_score": round(qual, 1),
        "approach_family": _infer_approach_family(feats, big_o),
        "features": feats,
    }


def get_complexity_metrics() -> Dict[str, Any]:
    return _load_or_train()["metrics"]
