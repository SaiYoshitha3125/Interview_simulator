"""Resume-to-Interview Skill Matcher: extracts skills from PDF/TXT resumes, maps them to
course subjects via TF-IDF + keyword taxonomy, auto-weights interviews, and compares
Claimed Resume Skills vs. Verified Interview Performance."""
import io
import re
from typing import Any, Dict, List, Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlmodel import Session, select

from ..models import Subject

SKILL_TAXONOMY: Dict[str, List[str]] = {
    "Arrays & Strings": ["array", "arrays", "string", "strings", "two pointer", "sliding window", "hashing", "hash map", "hashmap", "prefix sum"],
    "Trees & Graphs": ["tree", "trees", "graph", "graphs", "bfs", "dfs", "dijkstra", "bst", "binary tree", "trie", "shortest path", "topological"],
    "Dynamic Programming": ["dynamic programming", "dp", "memoization", "knapsack", "tabulation", "recursion", "backtracking", "subsequence"],
    "Data Structures": ["data structure", "data structures", "stack", "queue", "heap", "priority queue", "linked list", "lru", "cache", "dsa"],
    "Python": ["python", "python3", "fastapi", "django", "flask", "pandas", "numpy", "pytest", "asyncio", "comprehension", "decorator"],
    "SQL & Databases": ["sql", "sqlite", "postgres", "postgresql", "mysql", "database", "join", "joins", "group by", "window function", "rdbms", "query", "nosql", "mongodb"],
    "Algorithms": ["algorithm", "algorithms", "sorting", "binary search", "greedy", "divide and conquer", "complexity", "big-o", "leetcode"],
    "System Design": ["system design", "microservices", "distributed", "load balancer", "redis", "kafka", "rest api", "scalability", "docker", "kubernetes", "aws", "cloud"],
    "JavaScript & Web": ["javascript", "typescript", "react", "node", "nodejs", "express", "html", "css", "frontend", "fullstack"],
    "Java & C++": ["java", "spring", "c++", "cpp", "stl", "oop", "object oriented", "multithreading"],
    "Machine Learning": ["machine learning", "scikit-learn", "sklearn", "pytorch", "tensorflow", "nlp", "deep learning", "regression", "classification", "xgboost"],
}


def extract_resume_text(raw_bytes: bytes, filename: str = "") -> str:
    """Extract readable plain text from a PDF or UTF-8 text resume."""
    if not raw_bytes:
        return ""
    is_pdf = filename.lower().endswith(".pdf") or raw_bytes[:5] == b"%PDF-"
    if is_pdf:
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [p.extract_text() or "" for p in reader.pages[:15]]
            text = "\n".join(pages).strip()
            if text:
                return text[:40_000]
        except Exception:
            pass
    try:
        return raw_bytes.decode("utf-8", errors="ignore")[:40_000]
    except Exception:
        return ""


def parse_resume_profile(db: Session, text: str) -> Dict[str, Any]:
    """Extract skills and compute subject alignment weights from resume text."""
    clean = (text or "").strip()
    low = clean.lower()

    claimed_skills: List[str] = []
    skill_categories: Dict[str, List[str]] = {}
    for cat, kws in SKILL_TAXONOMY.items():
        hits = [kw for kw in kws if re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", low)]
        if hits:
            skill_categories[cat] = hits
            claimed_skills.append(cat)

    # Match against every active Subject in the DB using TF-IDF cosine similarity + direct keyword hits
    subjects = db.exec(select(Subject).where(Subject.is_active == True).order_by(Subject.id)).all()  # noqa: E712
    subject_weights: Dict[str, float] = {}
    subject_matches: List[Dict[str, Any]] = []

    if subjects and clean:
        subj_docs = []
        for s in subjects:
            extra = " ".join(
                kws_str
                for cat, kws in SKILL_TAXONOMY.items()
                if any(tok in s.name.lower() for tok in cat.lower().split() if len(tok) > 2)
                for kws_str in kws
            )
            subj_docs.append(f"{s.name} {s.description} {extra}".strip())
        try:
            vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
            mat = vec.fit_transform([clean] + subj_docs)
            sims = cosine_similarity(mat[0:1], mat[1:]).flatten()
        except Exception:
            sims = [0.25] * len(subjects)

        for s, sim in zip(subjects, sims):
            name_hit = 1.0 if s.name.lower() in low else 0.0
            token_hits = sum(1 for tok in re.findall(r"[a-z]{3,}", s.name.lower()) if tok in low)
            score = min(1.0, float(sim) * 2.2 + 0.45 * name_hit + 0.18 * token_hits)
            # Higher weight (1.0 - 2.2) for subjects strongly claimed on resume so the interview verifies them deeply
            weight = round(1.0 + min(1.2, score * 1.2), 2)
            subject_weights[str(s.id)] = weight
            subject_matches.append({
                "subject_id": s.id,
                "subject": s.name,
                "course_id": s.course_id,
                "resume_strength_pct": round(min(99.0, max(10.0, score * 100.0)), 1),
                "recommended_weight": weight,
                "claimed": score >= 0.28,
            })

    subject_matches.sort(key=lambda x: -x["resume_strength_pct"])
    return {
        "word_count": len(re.findall(r"\w+", clean)),
        "claimed_skills": claimed_skills,
        "skill_details": skill_categories,
        "subject_weights": subject_weights,
        "subject_matches": subject_matches,
        "excerpt": clean[:600],
    }


def compare_resume_vs_verified(
    resume_profile: Optional[Dict[str, Any]],
    verified_skills: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Compare skills claimed on a student's resume against verified adaptive interview scores."""
    if not resume_profile or not resume_profile.get("subject_matches"):
        return None
    by_sid = {int(m["subject_id"]): m for m in resume_profile.get("subject_matches", [])}
    rows = []
    verified_count = 0
    gap_count = 0
    for sk in verified_skills:
        sid = int(sk["subject_id"])
        rm = by_sid.get(sid)
        claimed_pct = float(rm["resume_strength_pct"]) if rm else 20.0
        claimed = bool(rm["claimed"]) if rm else False
        ver_pct = float(sk["pct"])
        asked = int(sk.get("n") or 0)
        if asked == 0:
            status = "Not assessed"
        elif claimed and ver_pct >= 65:
            status = "Verified match"
            verified_count += 1
        elif claimed and ver_pct < 50:
            status = "Overclaimed gap"
            gap_count += 1
        elif not claimed and ver_pct >= 70:
            status = "Hidden strength"
            verified_count += 1
        else:
            status = "Developing"
        rows.append({
            "subject_id": sid,
            "subject": sk["subject"],
            "claimed_on_resume": claimed,
            "resume_signal_pct": round(claimed_pct, 1),
            "verified_score_pct": round(ver_pct, 1),
            "questions_asked": asked,
            "gap": round(ver_pct - claimed_pct, 1),
            "status": status,
        })

    return {
        "claimed_skills": resume_profile.get("claimed_skills", []),
        "verified_matches": verified_count,
        "overclaimed_gaps": gap_count,
        "rows": rows,
    }
