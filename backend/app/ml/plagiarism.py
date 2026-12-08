"""Cross-Candidate AST & Semantic Code Similarity / Plagiarism Detector.
Alpha-renames identifiers and normalizes AST node sequences so renamed variables still match."""
import ast
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Any, Dict, List

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlmodel import Session, select

from ..models import InterviewSession, Question, Submission


def _ast_fingerprint(code: str) -> str:
    """Convert Python code into an identifier-invariant AST token stream."""
    try:
        tree = ast.parse(code or "")
    except SyntaxError:
        return ""
    tokens: List[str] = []
    var_map: Dict[str, str] = {}

    def _var(name: str) -> str:
        if name not in var_map:
            var_map[name] = f"V{len(var_map)}"
        return var_map[name]

    for node in ast.walk(tree):
        cls = type(node).__name__
        if isinstance(node, ast.Name):
            tokens.append(f"Name:{_var(node.id)}")
        elif isinstance(node, ast.FunctionDef):
            tokens.append(f"FuncDef:{len(node.args.args)}")
        elif isinstance(node, ast.Constant):
            tokens.append(f"Const:{type(node.value).__name__}")
        elif isinstance(node, ast.BinOp):
            tokens.append(f"BinOp:{type(node.op).__name__}")
        elif isinstance(node, ast.Compare):
            ops = ",".join(type(o).__name__ for o in node.ops)
            tokens.append(f"Cmp:{ops}")
        elif isinstance(node, ast.Call):
            fn = node.func.attr if isinstance(node.func, ast.Attribute) else (node.func.id if isinstance(node.func, ast.Name) else "call")
            tokens.append(f"Call:{fn}")
        else:
            tokens.append(cls)
    return " ".join(tokens)


def detect_plagiarism(db: Session, threshold: float = 0.80) -> Dict[str, Any]:
    """Scan all non-blank submissions across sessions and detect semantically similar code pairs."""
    subs = db.exec(select(Submission).order_by(Submission.id)).all()
    sessions = {s.id: s for s in db.exec(select(InterviewSession)).all()}
    questions = {q.id: q for q in db.exec(select(Question)).all()}

    by_q: Dict[int, List[Submission]] = defaultdict(list)
    for sub in subs:
        if sub.code and len(sub.code.strip()) >= 30:
            by_q[sub.question_id].append(sub)

    flagged_pairs: List[Dict[str, Any]] = []
    total_compared = 0

    for qid, q_subs in by_q.items():
        if len(q_subs) < 2:
            continue
        q = questions.get(qid)
        fps = [_ast_fingerprint(s.code) for s in q_subs]
        valid = [(s, fp) for s, fp in zip(q_subs, fps) if len(fp.split()) >= 8]
        if len(valid) < 2:
            continue

        docs = [fp for _, fp in valid]
        try:
            vec = TfidfVectorizer(ngram_range=(1, 3), token_pattern=r"\S+")
            mat = vec.fit_transform(docs)
            cos = cosine_similarity(mat)
        except Exception:
            continue

        n = len(valid)
        for i in range(n):
            for j in range(i + 1, n):
                s1, fp1 = valid[i]
                s2, fp2 = valid[j]
                if s1.session_id == s2.session_id:
                    continue
                sess1, sess2 = sessions.get(s1.session_id), sessions.get(s2.session_id)
                # Skip same student retaking the exam
                if sess1 and sess2 and sess1.student_id and sess1.student_id == sess2.student_id:
                    continue
                total_compared += 1
                token_sim = float(cos[i, j])
                seq_sim = SequenceMatcher(None, fp1.split()[:200], fp2.split()[:200]).ratio()
                combined = 0.55 * token_sim + 0.45 * seq_sim
                if combined >= threshold:
                    exact_match = s1.code.strip() == s2.code.strip()
                    flagged_pairs.append({
                        "question_id": qid,
                        "question_title": q.title if q else str(qid),
                        "similarity_pct": round(combined * 100.0, 1),
                        "ast_sequence_pct": round(seq_sim * 100.0, 1),
                        "tfidf_cosine_pct": round(token_sim * 100.0, 1),
                        "match_type": "Exact Copy" if exact_match else "Renamed / Structural Clone",
                        "risk": "high" if combined >= 0.90 else "medium",
                        "candidate_a": {
                            "session_id": s1.session_id,
                            "name": sess1.candidate_name if sess1 else s1.session_id[:8],
                            "code": s1.code,
                        },
                        "candidate_b": {
                            "session_id": s2.session_id,
                            "name": sess2.candidate_name if sess2 else s2.session_id[:8],
                            "code": s2.code,
                        },
                    })

    flagged_pairs.sort(key=lambda x: -x["similarity_pct"])
    return {
        "threshold_pct": round(threshold * 100.0, 1),
        "pairs_compared": total_compared,
        "flagged_count": len(flagged_pairs),
        "flagged_pairs": flagged_pairs[:40],
    }
