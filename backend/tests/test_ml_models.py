"""End-to-end and unit tests for the ML intelligence layer and Student Skillset Analyzer."""
from sqlmodel import Session, select

from app import services
from app.db import engine
from app.ml import analyze_code_ml, analyze_integrity_ml
from app.models import Question


def _questions():
    with Session(engine) as db:
        return {q.id: services.q_dict(q) | {"ref": q.reference_solution} for q in db.exec(select(Question)).all()}


def test_big_o_and_code_quality_ml():
    cases = [
        ("def f(x):\n    return x * 2 + 1\n", {"O(1)"}),
        (
            "def bsearch(a, t):\n    lo, hi = 0, len(a) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n"
            "        if a[mid] == t: return mid\n        elif a[mid] < t: lo = mid + 1\n        else: hi = mid - 1\n    return -1\n",
            {"O(log n)"},
        ),
        (
            "def two_sum(nums, target):\n    seen = {}\n    for i, x in enumerate(nums):\n"
            "        if target - x in seen:\n            return [seen[target - x], i]\n        seen[x] = i\n    return []\n",
            {"O(n)"},
        ),
        (
            "def sort_solve(nums):\n    arr = sorted(nums)\n    return arr\n",
            {"O(n log n)"},
        ),
        (
            "def pairs(nums):\n    ans = 0\n    for i in range(len(nums)):\n        for j in range(i + 1, len(nums)):\n"
            "            if nums[i] == nums[j]: ans += 1\n    return ans\n",
            {"O(n^2)"},
        ),
        (
            "def fib(n):\n    if n <= 1: return n\n    return fib(n - 1) + fib(n - 2)\n",
            {"O(2^n)"},
        ),
    ]
    for code, expected_set in cases:
        res = analyze_code_ml(code, [{"passed": True, "runtime_ms": 0.4}])
        assert res["big_o"] in expected_set, f"Expected {expected_set}, got {res['big_o']} for:\n{code}"
        assert 0.0 <= res["quality_score"] <= 100.0
        assert res["approach_family"]
        assert res["big_o_confidence"] > 0.3


def test_behavioral_integrity_ml():
    authentic = analyze_integrity_ml(
        {
            "duration_s": 145,
            "edit_count": 78,
            "backspace_count": 14,
            "paste_chars": 0,
            "paste_events": 0,
            "focus_losses": 0,
            "runs_before_submit": 3,
            "time_to_first_edit_s": 8,
            "pause_ms_max": 7500,
        },
        code_len=240,
    )
    assert authentic["risk_level"] == "low"
    assert authentic["authenticity_score"] >= 70.0
    assert not authentic["anomaly_flag"]

    suspicious = analyze_integrity_ml(
        {
            "duration_s": 14,
            "edit_count": 2,
            "backspace_count": 0,
            "paste_chars": 260,
            "paste_events": 2,
            "focus_losses": 5,
            "runs_before_submit": 0,
            "time_to_first_edit_s": 1.2,
            "pause_ms_max": 2000,
        },
        code_len=270,
    )
    assert suspicious["risk_level"] in ("medium", "high")
    assert suspicious["authenticity_score"] < authentic["authenticity_score"]
    assert suspicious["reasons"]


def test_student_skillset_analyzer_recommendations_and_copilot(client, admin):
    qs = _questions()
    # Register a student and run a 4-question exam
    reg = client.post(
        "/api/student/register",
        json={"name": "Skillset Tester", "email": "skillset@example.com", "password": "password123"},
    )
    assert reg.status_code == 200, reg.text
    st_hdr = {"Authorization": "Bearer " + reg.json()["token"]}
    st_id = reg.json()["student"]["id"]

    # Temporarily shorten n_max to 4 for fast end-to-end ML test
    prev = client.get("/api/admin/settings", headers=admin).json()
    client.put("/api/admin/settings", headers=admin, json={"n_max": 4})
    try:
        courses = client.get("/api/student/courses", headers=st_hdr).json()
        cid = courses[0]["id"]
        ex = client.post("/api/student/exams", headers=st_hdr, json={"course_id": cid}).json()
        sid = ex["session_id"]
        sess_hdr = {**st_hdr, "X-Session-Token": ex["access_token"]}

        for step in range(4):
            st = client.get(f"/api/sessions/{sid}", headers=sess_hdr).json()
            if st["status"] == "completed":
                break
            q = st["question"]
            # Check run endpoint includes ml_code
            run = client.post(
                f"/api/sessions/{sid}/run",
                headers=sess_hdr,
                json={"question_id": q["id"], "code": qs[q["id"]]["ref"]},
            )
            assert run.status_code == 200
            assert "ml_code" in run.json() and run.json()["ml_code"]["big_o"] != "N/A"

            # Submit 3 reference answers and 1 weak/failing answer so strengths & weaknesses both appear
            code = qs[q["id"]]["ref"] if step < 3 else f"def {q['function_name']}(*a):\n    return None\n"
            sub = client.post(
                f"/api/sessions/{sid}/submit",
                headers=sess_hdr,
                json={
                    "question_id": q["id"],
                    "code": code,
                    "telemetry": {
                        "duration_s": 90,
                        "edit_count": 45,
                        "backspace_count": 8,
                        "runs_before_submit": 2,
                        "time_to_first_edit_s": 5,
                    },
                },
            )
            assert sub.status_code == 200, sub.text
            res = sub.json()["result"]
            assert "ml_code" in res and "ml_integrity" in res

        # Completed report includes full ml_analysis
        rep = client.get(f"/api/sessions/{sid}/report", headers=sess_hdr).json()
        ml = rep["ml_analysis"]
        assert ml["analyzed_answers"] == 4
        assert len(ml["competencies"]) == 6
        assert ml["archetype"]["name"]
        assert len(ml["role_readiness"]) == 4
        assert len(ml["xai_drivers"]) == 6
        assert ml["multivariate_kalman"]["subjects"]
        assert ml["copilot"]["suggested_followups"]

        # Student cross-exam skillset endpoint
        sk = client.get("/api/student/skillset", headers=st_hdr)
        assert sk.status_code == 200, sk.text
        sk_data = sk.json()
        assert sk_data["analyzed_answers"] == 4
        assert sk_data["overall_skill_index"] > 0

        # Admin student skillset & session ml-analysis endpoints
        adm_sk = client.get(f"/api/admin/students/{st_id}/skillset", headers=admin)
        assert adm_sk.status_code == 200 and adm_sk.json()["analyzed_answers"] == 4
        adm_sess = client.get(f"/api/admin/sessions/{sid}/ml-analysis", headers=admin)
        assert adm_sess.status_code == 200 and adm_sess.json()["copilot"]["suggested_followups"]

        # Personalized ZPD study path & TF-IDF mentor recommender
        recs = client.get("/api/student/recommendations", headers=st_hdr)
        assert recs.status_code == 200, recs.text
        rec_data = recs.json()
        assert len(rec_data["study_plan"]) >= 1
        assert len(rec_data["recommended_mentors"]) >= 1
        assert 0 < rec_data["recommended_mentors"][0]["match_pct"] <= 100

        # Admin ML overview endpoint (all model metrics + covariance matrix + student profiles)
        ov = client.get("/api/admin/ml/overview", headers=admin)
        assert ov.status_code == 200, ov.text
        ov_data = ov.json()
        assert ov_data["models"]["complexity_and_quality"]["cv_accuracy"] > 0.85
        assert ov_data["models"]["behavioral_integrity"]["cv_roc_auc"] > 0.90
        assert len(ov_data["covariance"]["subjects"]) >= 4
        assert any(p["student_id"] == st_id for p in ov_data["student_profiles"])
    finally:
        client.put("/api/admin/settings", headers=admin, json={"n_max": prev["n_max"]})


def test_covariance_propagation_and_irt_calibration_apply(client, admin):
    qs = _questions()
    prev = client.get("/api/admin/settings", headers=admin).json()
    client.put(
        "/api/admin/settings",
        headers=admin,
        json={"n_max": 4, "use_covariance_propagation": True},
    )
    try:
        r = client.post("/api/sessions", json={"name": "Cov Tester", "email": "cov@example.com"})
        assert r.status_code == 200
        sid, h = r.json()["session_id"], {"X-Session-Token": r.json()["access_token"]}

        for _ in range(4):
            st = client.get(f"/api/sessions/{sid}", headers=h).json()
            if st["status"] == "completed":
                break
            q = st["question"]
            sub = client.post(
                f"/api/sessions/{sid}/submit",
                headers=h,
                json={"question_id": q["id"], "code": qs[q["id"]]["ref"], "telemetry": {"edit_count": 30, "duration_s": 80}},
            )
            assert sub.status_code == 200, sub.text

        # Cryptographic ledger replay must STILL verify 100% with covariance-propagated secondary updates!
        v = client.post(f"/api/admin/sessions/{sid}/verify", headers=admin).json()
        assert v["ok"], v

        # Joint 2PL IRT calibration endpoint & apply endpoint
        irt = client.get("/api/admin/calibration/irt", headers=admin)
        assert irt.status_code == 200, irt.text
        rows = irt.json()
        assert len(rows) >= 20 and len(rows[0]["icc"]) == 13
        target = rows[0]
        apply_res = client.post(
            "/api/admin/calibration/apply",
            headers=admin,
            json={"items": [{"question_id": target["question_id"], "difficulty": 0.45, "discrimination": 1.35}]},
        )
        assert apply_res.status_code == 200, apply_res.text
        applied = apply_res.json()
        assert applied["applied"] == 1
        assert applied["questions"][0]["difficulty"] == 0.45
        assert applied["questions"][0]["discrimination"] == 1.35
    finally:
        client.put(
            "/api/admin/settings",
            headers=admin,
            json={"n_max": prev["n_max"], "use_covariance_propagation": prev["use_covariance_propagation"]},
        )
