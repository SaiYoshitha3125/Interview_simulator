"""Voice & Speech Interview Analyzer: scores technical communication clarity, filler rate,
complexity articulation, speaking pace, and code-to-explanation alignment."""
import re
from typing import Any, Dict, List

_FILLERS = {
    "um", "uh", "erm", "like", "basically", "actually", "literally", "kind of", "sort of",
    "you know", "i mean", "well", "hmm",
}
_TECH_TERMS = {
    "time", "space", "complexity", "o(1)", "o(n)", "o(log", "o(n^2)", "linear", "logarithmic",
    "quadratic", "constant", "hash", "map", "dict", "dictionary", "set", "array", "list",
    "pointer", "two pointers", "sliding window", "binary search", "stack", "queue", "heap",
    "tree", "graph", "bfs", "dfs", "dynamic programming", "dp", "memoization", "recursion",
    "base case", "edge case", "empty", "null", "boundary", "sort", "sorted", "index",
    "iterate", "loop", "invariant", "tradeoff", "trade-off", "join", "group by", "aggregate",
    "subquery", "cte", "window", "optimize", "optimal", "brute force",
}
_STRUCTURE_MARKERS = [
    "first", "second", "then", "next", "finally", "because", "therefore", "however",
    "approach", "idea", "edge case", "complexity", "tradeoff", "trade-off",
]


def analyze_communication(transcript: str, code: str = "", duration_s: float = 0.0) -> Dict[str, Any]:
    """Evaluate a candidate's spoken explanation transcript alongside their submitted code."""
    text = (transcript or "").strip()
    if not text:
        return {
            "has_voice": False,
            "communication_score": None,
            "word_count": 0,
            "wpm": None,
            "filler_rate_pct": 0.0,
            "technical_depth_score": 0.0,
            "code_alignment_score": 0.0,
            "clarity_score": 0.0,
            "detected_terms": [],
            "feedback": [],
        }

    low = text.lower()
    words = re.findall(r"[a-zA-Z0-9_']+", low)
    n_words = max(1, len(words))

    # Filler word rate
    filler_hits = 0
    for f in _FILLERS:
        if " " in f:
            filler_hits += len(re.findall(r"\b" + re.escape(f) + r"\b", low))
        else:
            filler_hits += sum(1 for w in words if w == f)
    filler_rate = round(100.0 * filler_hits / n_words, 1)

    # Technical depth & terminology
    found_terms = sorted({t for t in _TECH_TERMS if t in low})
    tech_score = min(100.0, 28.0 + len(found_terms) * 11.5)

    # Structure & clarity (sentence length balance, logical connectors, low filler)
    structure_hits = sum(1 for m in _STRUCTURE_MARKERS if m in low)
    clarity = 68.0 + min(22.0, structure_hits * 5.5) - min(35.0, filler_rate * 2.2)
    if n_words < 12:
        clarity -= 18.0
    clarity = max(15.0, min(100.0, clarity))

    # Speaking pace (ideal technical explanation pace: 100-165 WPM)
    wpm = None
    pace_bonus = 0.0
    if duration_s and duration_s >= 5.0:
        wpm = round(n_words / (duration_s / 60.0), 1)
        if 95 <= wpm <= 170:
            pace_bonus = 8.0
        elif wpm < 60 or wpm > 210:
            pace_bonus = -6.0

    # Code-to-speech alignment: overlap of code identifiers/constructs mentioned in speech
    code_low = (code or "").lower()
    code_signals = []
    if any(k in code_low for k in ("dict", "{}", "set(", "counter", "defaultdict", "map(")):
        code_signals.append(("hash", any(k in low for k in ("hash", "map", "dict", "set", "lookup", "table"))))
    if any(k in code_low for k in ("for ", "while ")):
        code_signals.append(("loop", any(k in low for k in ("loop", "iterate", "scan", "pass", "pointer", "o(n)", "linear"))))
    if any(k in code_low for k in ("sort(", "sorted(")):
        code_signals.append(("sort", any(k in low for k in ("sort", "n log n", "order"))))
    if "def " in code_low and code_low.count("(") >= 3:
        code_signals.append(("edge", any(k in low for k in ("edge", "base", "empty", "return", "case", "condition"))))

    if code_signals:
        matched = sum(1 for _, ok in code_signals if ok)
        alignment = 45.0 + 55.0 * (matched / len(code_signals))
    else:
        alignment = 70.0 if n_words >= 15 else 50.0

    overall = max(
        10.0,
        min(100.0, 0.38 * tech_score + 0.34 * clarity + 0.28 * alignment + pace_bonus),
    )

    feedback: List[str] = []
    if len(found_terms) >= 4:
        feedback.append(f"Strong technical vocabulary ({', '.join(found_terms[:4])}).")
    else:
        feedback.append("Explicitly state your time/space Big-O complexity and data structure trade-offs.")
    if filler_rate > 7.0:
        feedback.append(f"Filler-word rate is {filler_rate}% — pause briefly instead of saying 'um'/'like'.")
    else:
        feedback.append(f"Clean, concise delivery (filler rate {filler_rate}%).")
    if alignment >= 75.0:
        feedback.append("Spoken explanation aligns closely with the submitted implementation.")
    else:
        feedback.append("Walk through key loops, hash structures, and edge cases in your code out loud.")

    return {
        "has_voice": True,
        "communication_score": round(overall, 1),
        "word_count": n_words,
        "wpm": wpm,
        "filler_rate_pct": filler_rate,
        "technical_depth_score": round(tech_score, 1),
        "code_alignment_score": round(alignment, 1),
        "clarity_score": round(clarity, 1),
        "detected_terms": found_terms[:10],
        "feedback": feedback,
    }
