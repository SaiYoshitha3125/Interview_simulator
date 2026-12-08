"""End-to-end tests for Voice Analyzer, Resume Matcher, AST Plagiarism, AI Code Review,
Multi-Language JS Sandbox, Replay DVR, Whiteboard WS, PDF Certificates, Peer Mock,
Skill Badges, Proctoring Signals, and Mentor RBAC Portal."""
from sqlmodel import Session, select

from app import services
from app.db import engine
from app.ml import analyze_communication, analyze_integrity_ml, review_code_lines
from app.models import Question


def _questions():
    with Session(engine) as db:
        return {q.id: services.q_dict(q) | {"ref": q.reference_solution} for q in db.exec(select(Question)).all()}


def test_voice_communication_code_review_and_proctoring_signals():
    comm = analyze_communication(
        "First I use a hash map dictionary to store seen values so the lookup is O(1) and the overall loop runs in O(n) linear time. I also handle empty array edge cases.",
        code="def two_sum(nums, target):\n    seen = {}\n    for i, x in enumerate(nums):\n        if target - x in seen: return [seen[target - x], i]\n        seen[x] = i\n",
        duration_s=18.0,
    )
    assert comm["has_voice"] is True
    assert comm["communication_score"] >= 75.0
    assert comm["filler_rate_pct"] < 5.0

    # AI line-by-line review flags nested loops + bare except + unused variable
    bad_code = (
        "def slow(nums):\n"
        "    unused_x = 42\n"
        "    for i in range(len(nums)):\n"
        "        for j in range(len(nums)):\n"
        "            try:\n"
        "                pass\n"
        "            except:\n"
        "                pass\n"
    )
    rev = review_code_lines(bad_code)
    cats = {f["category"] for f in rev["findings"]}
    assert "Complexity" in cats
    assert "Reliability" in cats
    assert "Cleanliness" in cats

    # Proctoring signals lower authenticity score and add explicit reasons
    clean = analyze_integrity_ml({"duration_s": 100, "edit_count": 50, "runs_before_submit": 2}, 150)
    proctored_bad = analyze_integrity_ml(
        {"duration_s": 100, "edit_count": 50, "runs_before_submit": 2, "fullscreen_exits": 3, "visibility_switches": 5, "webcam_presence_pct": 40},
        150,
    )
    assert proctored_bad["authenticity_score"] < clean["authenticity_score"]
    assert any("fullscreen" in r.lower() for r in proctored_bad["reasons"])


def test_javascript_multilanguage_sandbox_execution(client):
    # Find Two Sum question and execute a real JavaScript solution via Node.js sandbox
    with Session(engine) as db:
        two_sum = db.exec(select(Question).where(Question.function_name == "two_sum")).first()
        assert two_sum is not None
        qd = services.q_dict(two_sum)
    from app import sandbox
    js_code = """
function two_sum(nums, target) {
  const seen = new Map();
  for (let i = 0; i < nums.length; i++) {
    const comp = target - nums[i];
    if (seen.has(comp)) return [seen.get(comp), i];
    seen.set(nums[i], i);
  }
  return [];
}
"""
    res = sandbox.run_tests(js_code, qd, "T0", language="javascript")
    assert not res["fatal"], res
    assert all(t["passed"] for t in res["tests"]), res


def test_resume_matcher_certificate_pdf_replay_badges_and_plagiarism(client, admin):
    qs = _questions()
    prev = client.get("/api/admin/settings", headers=admin).json()
    client.put("/api/admin/settings", headers=admin, json={"n_max": 3})
    try:
        # Register student A and upload resume text
        r1 = client.post("/api/student/register", json={"name": "Resume Alice", "email": "alice_plat@example.com", "password": "password123"})
        assert r1.status_code == 200
        h1 = {"Authorization": "Bearer " + r1.json()["token"]}

        up = client.post(
            "/api/student/resume/text",
            headers=h1,
            json={
                "filename": "alice_resume.txt",
                "text": "Senior Python developer experienced in arrays, strings, hashing, recursion, dynamic programming, and graph BFS/DFS algorithms.",
            },
        )
        assert up.status_code == 200, up.text
        assert up.json()["uploaded"] is True
        assert len(up.json()["claimed_skills"]) >= 3

        courses = client.get("/api/student/courses", headers=h1).json()
        cid = courses[0]["id"]
        ex = client.post("/api/student/exams", headers=h1, json={"course_id": cid, "use_resume_weights": True}).json()
        sid = ex["session_id"]
        sh = {**h1, "X-Session-Token": ex["access_token"]}

        asked_qids = []
        for _ in range(3):
            st = client.get(f"/api/sessions/{sid}", headers=sh).json()
            if st["status"] == "completed":
                break
            q = st["question"]
            asked_qids.append(q["id"])
            client.post(f"/api/sessions/{sid}/run", headers=sh, json={"question_id": q["id"], "code": qs[q["id"]]["ref"]})
            sub = client.post(
                f"/api/sessions/{sid}/submit",
                headers=sh,
                json={
                    "question_id": q["id"],
                    "code": qs[q["id"]]["ref"],
                    "telemetry": {
                        "duration_s": 75,
                        "edit_count": 40,
                        "runs_before_submit": 1,
                        "voice_transcript": "First I iterate in O(n) linear time using a hash map and check edge cases.",
                        "voice_duration_s": 12,
                    },
                },
            )
            assert sub.status_code == 200, sub.text
            assert sub.json()["result"]["voice_analysis"]["has_voice"] is True

        # Report has resume comparison, line-by-line code review, and voice communication summary
        rep = client.get(f"/api/sessions/{sid}/report", headers=sh).json()
        assert rep["resume_comparison"] is not None
        assert rep["ml_analysis"]["communication_summary"]["has_voice"] is True
        assert "code_review" in rep["submissions"][0]

        # Public verifier & PDF certificate (no auth required!)
        ver = client.get(f"/api/public/verify/{sid}")
        assert ver.status_code == 200 and ver.json()["verified"] is True
        pdf = client.get(f"/api/public/verify/{sid}/certificate.pdf")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")

        # Session Replay DVR frames exist
        replay = client.get(f"/api/admin/sessions/{sid}/replay", headers=admin)
        assert replay.status_code == 200 and replay.json()["count"] >= 3

        # Student badges & XP
        bdg = client.get("/api/student/badges", headers=h1)
        assert bdg.status_code == 200 and bdg.json()["earned_count"] >= 2

        # Create second candidate submitting structurally identical code (renamed variables) -> AST plagiarism detector flags it!
        g = client.post("/api/sessions", json={"name": "Clone Bob", "email": "bob_clone@example.com"}).json()
        gsid, gh = g["session_id"], {"X-Session-Token": g["access_token"]}
        for _ in range(3):
            st = client.get(f"/api/sessions/{gsid}", headers=gh).json()
            if st["status"] == "completed":
                break
            q = st["question"]
            # Rename a couple identifiers to verify identifier-invariant AST clone detection
            renamed = qs[q["id"]]["ref"].replace("nums", "arr_data").replace("seen", "lookup_tbl")
            client.post(f"/api/sessions/{gsid}/submit", headers=gh, json={"question_id": q["id"], "code": renamed, "telemetry": {"edit_count": 10}})

        plag = client.get("/api/admin/ml/plagiarism?threshold=0.75", headers=admin)
        assert plag.status_code == 200
        assert plag.json()["pairs_compared"] >= 1
        assert plag.json()["flagged_count"] >= 1

        # Audit logs recorded settings change
        logs = client.get("/api/admin/audit-logs", headers=admin)
        assert logs.status_code == 200 and len(logs.json()) >= 1
    finally:
        client.put("/api/admin/settings", headers=admin, json={"n_max": prev["n_max"]})


def test_peer_mock_whiteboard_and_mentor_rbac(client, admin):
    # Register two students for Peer Mock
    r1 = client.post("/api/student/register", json={"name": "Host Maya", "email": "maya_peer@example.com", "password": "password123"})
    r2 = client.post("/api/student/register", json={"name": "Guest Leo", "email": "leo_peer@example.com", "password": "password123"})
    h1 = {"Authorization": "Bearer " + r1.json()["token"]}
    h2 = {"Authorization": "Bearer " + r2.json()["token"]}
    cid = client.get("/api/courses").json()[0]["id"]

    pr = client.post("/api/student/peer-rooms", headers=h1, json={"course_id": cid})
    assert pr.status_code == 200, pr.text
    code = pr.json()["code"]

    joined = client.post(f"/api/student/peer-rooms/{code}/join", headers=h2)
    assert joined.status_code == 200, joined.text
    psid = joined.json()["session_id"]

    hv = client.get(f"/api/student/peer-rooms/{code}/host-view", headers=h1)
    assert hv.status_code == 200 and hv.json()["ready"] is True

    # Test real-time Whiteboard sync over WebSocket between peer host (interviewer) and candidate!
    with client.websocket_connect(f"/api/ws/sessions/{psid}?student_token={r1.json()['token']}") as ws_host, \
         client.websocket_connect(f"/api/ws/sessions/{psid}?token={joined.json()['access_token']}") as ws_cand:
        init_h = None
        for _ in range(5):
            msg = ws_host.receive_json()
            if msg.get("type") == "init":
                init_h = msg
                break
        assert init_h and init_h["role"] == "interviewer"
        for _ in range(5):
            if ws_cand.receive_json().get("type") == "init":
                break
        ws_host.send_json({"type": "whiteboard_op", "op": {"tool": "box", "x1": 10, "y1": 10, "x2": 100, "y2": 60}})
        got_wb = False
        for _ in range(6):
            m = ws_cand.receive_json()
            if m.get("type") == "whiteboard_op":
                got_wb = True
                break
        assert got_wb

    # Test Mentor RBAC Portal login & strict session scoping (cannot access unrelated peer session -> 403!)
    mlogin = client.post("/api/mentor/login", json={"email": "aarav@mentor.local", "password": "mentor123"})
    assert mlogin.status_code == 200, mlogin.text
    mh = {"Authorization": "Bearer " + mlogin.json()["token"]}
    assert client.get("/api/mentor/me", headers=mh).status_code == 200
    assert client.get(f"/api/mentor/sessions/{psid}", headers=mh).status_code == 403
