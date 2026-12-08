"""Turns a code submission into graded evidence: static analysis, risk score, graded response r,
fault vector and reliability factor omega (see paper Sections III-B, III-C, IV-A)."""
import ast
import re
from typing import Any, Dict, List, Optional

from .ml.communication import analyze_communication
from .ml.complexity import analyze_code_ml
from .ml.integrity import analyze_integrity_ml

RISK_IMPORTS = {"os": .35, "sys": .2, "subprocess": .6, "socket": .6, "ctypes": .6, "shutil": .4, "requests": .5,
                "urllib": .5, "http": .5, "multiprocessing": .4, "importlib": .5, "pickle": .3, "signal": .3,
                "resource": .3, "pathlib": .2, "builtins": .4}
RISK_CALLS = {"eval": .5, "exec": .5, "compile": .4, "__import__": .5, "open": .3, "globals": .3, "breakpoint": .3}
RISK_ATTRS = {"__subclasses__": .5, "__globals__": .5, "__builtins__": .5, "__code__": .4, "__bases__": .4}
TIERS = {  # isolation tiers: memory (MB) and wall-clock limit (s); T3 refuses execution
    "T0": {"mem_mb": 256, "timeout_s": 10.0},
    "T1": {"mem_mb": 128, "timeout_s": 5.0},
    "T2": {"mem_mb": 64, "timeout_s": 3.0},
    "T3": None,
}
LOOPS = (ast.For, ast.While, ast.AsyncFor)
COMPS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def _depth(node: ast.AST) -> int:
    best = max((_depth(c) for c in ast.iter_child_nodes(node)), default=0)
    if isinstance(node, LOOPS):
        return best + 1
    if isinstance(node, COMPS):
        return best + len(node.generators)
    return best


def analyze(code: str, language: str = "python") -> Dict[str, Any]:
    lang = (language or "python").strip().lower()
    out: Dict[str, Any] = {"parse_ok": True, "error": None, "recursion": False, "max_loop_depth": 0,
                           "names": [], "risk": 0.0, "risk_flags": [], "tier": "T0", "language": lang}
    if lang != "python":
        # Lightweight static & security analyzer for JavaScript, C++, and Java
        src = code or ""
        flags: Dict[str, float] = {}
        risk_patterns = [
            (r"child_process|execSync|spawnSync|require\s*\(\s*['\"]fs['\"]", "js:system-io", 0.7),
            (r"process\.exit|globalThis|eval\s*\(", "js:eval-process", 0.5),
            (r"system\s*\(|popen\s*\(|<fstream>", "cpp:system-io", 0.7),
            (r"Runtime\.getRuntime|ProcessBuilder|java\.io\.File", "java:system-io", 0.7),
        ]
        for pat, label, w in risk_patterns:
            if re.search(pat, src):
                flags[label] = w
        # Approximate loop nesting depth from brace levels around for/while
        max_d = cur_d = 0
        brace_stack: List[bool] = []
        pending_loop = False
        for tok in re.findall(r"\b(?:for|while)\b|[{}]", src):
            if tok in ("for", "while"):
                pending_loop = True
            elif tok == "{":
                brace_stack.append(pending_loop)
                if pending_loop:
                    cur_d += 1
                    max_d = max(max_d, cur_d)
                pending_loop = False
            elif tok == "}" and brace_stack:
                if brace_stack.pop():
                    cur_d = max(0, cur_d - 1)
        out["max_loop_depth"] = max_d
        fn_match = re.search(r"function\s+([A-Za-z_]\w*)", src)
        if fn_match and len(re.findall(r"\b" + re.escape(fn_match.group(1)) + r"\s*\(", src)) >= 2:
            out["recursion"] = True
        out["names"] = sorted(set(re.findall(r"\b[A-Za-z_]\w*\b", src)))[:120]
        risk = min(1.0, sum(flags.values()))
        out["risk"], out["risk_flags"] = round(risk, 3), sorted(flags)
        out["tier"] = "T0" if risk < .2 else "T1" if risk < .5 else "T2" if risk < .8 else "T3"
        return out
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        out.update(parse_ok=False, error=f"{e.msg} (line {e.lineno})")
        return out
    names, flags = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
            if node.attr in RISK_ATTRS:
                flags[f"attr:{node.attr}"] = RISK_ATTRS[node.attr]
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for m in mods:
                root = m.split(".")[0]
                names.add(root)
                if root in RISK_IMPORTS:
                    flags[f"import:{root}"] = RISK_IMPORTS[root]
            if isinstance(node, ast.ImportFrom):
                names.update(a.name for a in node.names)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in RISK_CALLS:
            flags[f"call:{node.func.id}"] = RISK_CALLS[node.func.id]
        elif isinstance(node, ast.While) and isinstance(node.test, ast.Constant) and node.test.value is True:
            if not any(isinstance(n, ast.Break) for n in ast.walk(node)):
                flags["loop:while-true-no-break"] = 0.25
        elif isinstance(node, ast.FunctionDef):
            if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == node.name
                   for n in ast.walk(node)):
                out["recursion"] = True
    out["max_loop_depth"] = _depth(tree)
    out["names"] = sorted(names)
    risk = min(1.0, sum(flags.values()))
    out["risk"], out["risk_flags"] = round(risk, 3), sorted(flags)
    out["tier"] = "T0" if risk < .2 else "T1" if risk < .5 else "T2" if risk < .8 else "T3"
    return out


def approach_alignment(feat: Dict[str, Any], patterns: Dict[str, Any]) -> Optional[float]:
    checks: List[bool] = []
    if patterns.get("recursion") is not None:
        checks.append(bool(feat["recursion"]) == bool(patterns["recursion"]))
    if patterns.get("max_loop_depth") is not None:
        checks.append(feat["max_loop_depth"] <= int(patterns["max_loop_depth"]))
    if patterns.get("uses_any"):
        checks.append(any(n in feat["names"] for n in patterns["uses_any"]))
    if patterns.get("forbid_any"):
        checks.append(not any(n in feat["names"] for n in patterns["forbid_any"]))
    return sum(checks) / len(checks) if checks else None


def reliability(total_test_weight: float, telemetry: Dict[str, Any], code_len: int, s: Dict[str, Any]) -> Dict[str, float]:
    w_min = float(s["omega_min"])
    cov = max(w_min, min(1.0, total_test_weight / float(s["coverage_full_weight"])))
    tel, flagged = 1.0, False
    pasted = float(telemetry.get("paste_chars", 0) or 0)
    edits = int(telemetry.get("edit_count", 0) or 0)
    if code_len > 0 and pasted >= float(s["paste_flag_ratio"]) * code_len and edits < int(s["paste_flag_edits"]):
        tel, flagged = w_min, True
    omega = max(w_min, min(1.0, cov * tel))
    return {"omega": omega, "omega_cov": cov, "omega_tel": tel, "telemetry_flagged": flagged}


def score_submission(code: str, feat: Dict[str, Any], results: List[Dict[str, Any]], q: Dict[str, Any],
                     telemetry: Dict[str, Any], s: Dict[str, Any], timed_out: bool) -> Dict[str, Any]:
    tests = q["test_cases"]
    weights = [float(t.get("weight") or (s["edge_weight"] if t.get("edge") else 1.0)) for t in tests]
    total_w = sum(weights) or 1.0
    T = sum(w for w, r in zip(weights, results) if r["passed"]) / total_w
    blank = not code.strip()
    A_raw = approach_alignment(feat, q.get("approach_patterns") or {}) if feat["parse_ok"] else 0.0
    A = T if A_raw is None else A_raw
    ref_depth = q.get("reference_loop_depth")
    E = 1.0
    if ref_depth is not None and feat["parse_ok"]:
        E = 1.0 if feat["max_loop_depth"] <= ref_depth else max(0.0, 1 - 0.5 * (feat["max_loop_depth"] - ref_depth))
    if timed_out or any((r.get("error") or "").startswith("Time limit") for r in results):
        E = min(E, 0.2)
    if blank:
        T = A = E = 0.0
    r = max(0.0, min(1.0, s["w_test"] * T + s["w_approach"] * A + s["w_eff"] * E))
    # fault vector (rule based)
    faults: List[str] = []
    edge_fail = any((t.get("edge") and not res["passed"]) for t, res in zip(tests, results))
    normal_fail = any((not t.get("edge") and not res["passed"]) for t, res in zip(tests, results))
    if blank:
        faults.append("blank")
    elif not feat["parse_ok"]:
        faults.append("incomplete")
    else:
        if edge_fail and not normal_fail:
            faults.append("off_by_one_or_edge_case")
        if A_raw is not None and A_raw < 0.5 and T < 0.6:
            faults.append("wrong_approach")
        if T >= 0.9 and E < 0.6:
            faults.append("correct_but_inefficient")
        if timed_out or any((x.get("error") or "").startswith("Time limit") for x in results):
            faults.append("time_limit")
    verdict = "pass" if T >= 0.999 else "partial" if T > 0 else "fail"
    rel = reliability(sum(weights), telemetry, len(code), s)
    ml_code = analyze_code_ml(code, results)
    ml_int = analyze_integrity_ml(telemetry, len(code), float(s["omega_min"]))
    voice = analyze_communication(
        str(telemetry.get("voice_transcript") or ""),
        code=code,
        duration_s=float(telemetry.get("voice_duration_s") or 0),
    )
    if ml_int.get("risk_level") == "high":
        rel["omega_tel"] = min(rel["omega_tel"], float(ml_int["omega_ml"]))
        rel["omega"] = max(float(s["omega_min"]), min(1.0, rel["omega_cov"] * rel["omega_tel"]))
        rel["telemetry_flagged"] = True
    return {"T": T, "A": A, "E": E, "r": r, "faults": faults, "verdict": verdict,
            "ml_code": ml_code, "ml_integrity": ml_int, "voice_analysis": voice, **rel}
