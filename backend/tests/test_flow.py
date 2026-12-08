from sqlmodel import Session, select, text

from app.db import engine
from app.models import LedgerEvent, Question
from app import sandbox, services


def _questions():
    with Session(engine) as db:
        return {q.id: services.q_dict(q) | {"ref": q.reference_solution} for q in db.exec(select(Question)).all()}


def test_reference_solutions_pass_all_seeded_tests(client):
    qs = _questions()
    assert len(qs) == 28
    for q in qs.values():
        res = sandbox.run_tests(q["ref"], q, "T0")
        failed = [i for i, t in enumerate(res["tests"]) if not t["passed"]]
        assert not failed, f"{q['title']} failed tests {failed}: {res['fatal']} {[res['tests'][i] for i in failed][:1]}"


def _start(client, name="Ada", invite=None):
    r = client.post("/api/sessions", json={"name": name, "email": "ada@example.com", "invite_code": invite})
    assert r.status_code == 200, r.text
    d = r.json()
    return d["session_id"], {"X-Session-Token": d["access_token"]}


def test_full_interview_flow_and_ledger_verification(client, admin):
    qs = _questions()
    sid, h = _start(client)
    steps = 0
    while True:
        st = client.get(f"/api/sessions/{sid}", headers=h).json()
        if st["status"] == "completed":
            break
        q = st["question"]
        assert q and "reference_solution" not in q
        run = client.post(f"/api/sessions/{sid}/run", headers=h, json={"question_id": q["id"], "code": qs[q["id"]]["ref"]})
        assert run.status_code == 200 and run.json()["passed"] == run.json()["total"]
        r = client.post(f"/api/sessions/{sid}/submit", headers=h,
                        json={"question_id": q["id"], "code": qs[q["id"]]["ref"], "telemetry": {"edit_count": 40, "duration_s": 120}})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["result"]["verdict"] == "pass"
        steps += 1
        assert steps <= 12
        if body["finished"]:
            break
    assert steps == 12
    rep = client.get(f"/api/sessions/{sid}/report", headers=h).json()
    assert len(rep["skills"]) == 4 and all(s["n"] > 0 for s in rep["skills"])
    assert all(s["pct"] > 55 for s in rep["skills"])           # all-correct candidate should score well
    assert rep["ledger"]["signature"]
    v = client.post(f"/api/admin/sessions/{sid}/verify", headers=admin).json()
    assert v["ok"], v
    # tamper with a submission event directly in the database (bypassing the ORM guard)
    with Session(engine) as db:
        ev = db.exec(select(LedgerEvent).where(LedgerEvent.session_id == sid, LedgerEvent.type == "submission")).first()
        db.exec(text("UPDATE ledgerevent SET payload = json_set(payload, '$.r', 0.01) WHERE id = :i").bindparams(i=ev.id))
        db.commit()
    v2 = client.post(f"/api/admin/sessions/{sid}/verify", headers=admin).json()
    assert not v2["ok"]


def test_hidden_tests_are_not_leaked_and_session_token_required(client):
    qs = _questions()
    sid, h = _start(client, "Grace")
    q = client.get(f"/api/sessions/{sid}", headers=h).json()["question"]
    run = client.post(f"/api/sessions/{sid}/run", headers=h, json={"question_id": q["id"], "code": "def x():\n    pass\n"}).json()
    hidden = [t for t in run["tests"] if t["hidden"]]
    assert hidden and all("expected" not in t and "args" not in t for t in hidden)
    assert client.get(f"/api/sessions/{sid}").status_code == 404
    assert client.get(f"/api/sessions/{sid}", headers={"X-Session-Token": "nope"}).status_code == 404


def test_blank_and_syntax_error_submissions_score_zero_and_flag_faults(client):
    sid, h = _start(client, "Linus")
    q = client.get(f"/api/sessions/{sid}", headers=h).json()["question"]
    r = client.post(f"/api/sessions/{sid}/submit", headers=h, json={"question_id": q["id"], "code": "   "}).json()
    assert r["result"]["r"] == 0 and "blank" in r["result"]["faults"]
    q2 = r["next_question"]
    r2 = client.post(f"/api/sessions/{sid}/submit", headers=h, json={"question_id": q2["id"], "code": "def broken(:\n"}).json()
    assert "incomplete" in r2["result"]["faults"]
    stale = client.post(f"/api/sessions/{sid}/submit", headers=h, json={"question_id": q["id"], "code": "x=1"})
    assert stale.status_code == 409


def test_risky_code_is_refused_and_naive_fib_hits_time_limit(client):
    qs = _questions()
    fib = next(q for q in qs.values() if q["function_name"] == "fib")
    res = sandbox.run_tests("import subprocess\ndef fib(n):\n    return n\n", fib, "T3")
    assert res["refused"]
    from app import evidence
    assert evidence.analyze("import subprocess\nimport socket\nx = 1\n")["tier"] == "T3"
    naive = "def fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\n"
    feat, res = services.execute(naive, fib)
    sc = evidence.score_submission(naive, feat, res["tests"], fib, {}, services.DEFAULTS, res["timed_out"])
    assert sc["T"] < 1 and "time_limit" in sc["faults"] and sc["E"] <= 0.2


def test_ledger_rows_are_append_only(client):
    sid, _ = _start(client, "Tamper")
    with Session(engine) as db:
        ev = db.exec(select(LedgerEvent).where(LedgerEvent.session_id == sid)).first()
        ev.type = "hacked"
        db.add(ev)
        try:
            db.commit()
            assert False, "update should have been rejected"
        except ValueError:
            db.rollback()


def test_admin_crud_settings_invites_export_import(client, admin):
    assert client.get("/api/admin/subjects").status_code == 401
    subj = client.post("/api/admin/subjects", headers=admin, json={"name": "Concurrency", "weight": 2}).json()
    q = {"subject_id": subj["id"], "title": "Add One", "prompt": "Return x + 1", "function_name": "add_one", "difficulty": -0.5,
         "starter_code": "def add_one(x):\n    pass\n", "reference_solution": "def add_one(x):\n    return x + 1\n",
         "test_cases": [{"args": [1], "expected": 2}, {"args": [-1], "expected": 0, "edge": True}]}
    created = client.post("/api/admin/questions", headers=admin, json=q).json()
    val = client.post(f"/api/admin/questions/{created['id']}/validate", headers=admin).json()
    assert val["all_passed"]
    q["difficulty"] = 1.1
    upd = client.put(f"/api/admin/questions/{created['id']}", headers=admin, json=q).json()
    assert upd["version"] == 2 and upd["difficulty"] == 1.1
    bad = dict(q, function_name="not valid")
    assert client.put(f"/api/admin/questions/{created['id']}", headers=admin, json=bad).status_code == 422
    # settings are dynamic: closing open sessions forces an invite
    assert client.put("/api/admin/settings", headers=admin, json={"allow_open_sessions": False, "n_max": 3}).status_code == 200
    assert client.post("/api/sessions", json={"name": "X"}).status_code == 400
    inv = client.post("/api/admin/invites", headers=admin, json={"candidate_name": "Invited", "max_questions": 2,
                                                                   "subject_weights": {str(subj["id"]): 0}}).json()
    r = client.post("/api/sessions", json={"name": "", "invite_code": inv["code"]})
    assert r.status_code == 200
    assert client.post("/api/sessions", json={"name": "Again", "invite_code": inv["code"]}).status_code == 400  # one-time code
    exp = client.get("/api/admin/export", headers=admin).json()
    assert len(exp["questions"]) == 29
    exp["questions"][0]["title"] = "Two Sum (edited)"
    imp = client.post("/api/admin/import", headers=admin, json=exp).json()
    assert imp["created"] == 1 and imp["updated"] == 28
    assert client.put("/api/admin/settings", headers=admin, json={"allow_open_sessions": True, "n_max": 12}).status_code == 200
    assert client.put("/api/admin/settings", headers=admin, json={"bogus": 1}).status_code == 400
    cal = client.get("/api/admin/calibration", headers=admin).json()
    assert len(cal) >= 29
    assert client.get("/api/admin/stats", headers=admin).json()["sessions"] >= 3


def test_zero_weighted_subjects_never_crash_the_session(client, admin):
    qs = {q["id"]: q for q in client.get("/api/admin/questions", headers=admin).json()}
    subs = client.get("/api/admin/subjects", headers=admin).json()
    weights = {str(s["id"]): (1.0 if i == 0 else 0.0) for i, s in enumerate(subs)}
    inv = client.post("/api/admin/invites", headers=admin, json={"candidate_name": "Narrow", "max_questions": 20,
                                                                   "subject_weights": weights}).json()
    r = client.post("/api/sessions", json={"name": "", "invite_code": inv["code"]}).json()
    h = {"X-Session-Token": r["access_token"]}
    seen_subjects, finished, n = set(), False, 0
    while not finished:
        st = client.get(f"/api/sessions/{r['session_id']}", headers=h).json()
        q = st["question"]
        seen_subjects.add(q["subject"])
        resp = client.post(f"/api/sessions/{r['session_id']}/submit", headers=h,
                           json={"question_id": q["id"], "code": qs[q["id"]]["reference_solution"]})
        assert resp.status_code == 200, resp.text
        finished, n = resp.json()["finished"], n + 1
        assert n <= 20
    assert seen_subjects == {subs[0]["name"]}
    assert resp.json()["finish_reason"] in ("question bank exhausted", "target confidence reached")


def _finish_exam(client, sid, h, qs):
    """Answer every served question with its reference solution until the exam ends."""
    n, finished = 0, False
    while not finished:
        st = client.get(f"/api/sessions/{sid}", headers=h).json()
        q = st["question"]
        r = client.post(f"/api/sessions/{sid}/submit", headers=h,
                        json={"question_id": q["id"], "code": qs[q["id"]]["reference_solution"], "telemetry": {"edit_count": 50}})
        assert r.status_code == 200, r.text
        finished, n = r.json()["finished"], n + 1
        assert n <= 14
    return n


def test_courses_are_listed_publicly(client):
    cs = client.get("/api/courses").json()
    assert [c["name"] for c in cs][:3] == ["Data Structures & Algorithms", "Python Programming", "SQL & Databases"]
    assert all(c["n_questions"] > 0 and c["subjects"] for c in cs)


def test_student_accounts_exams_results_and_admin_report(client, admin):
    qs = {q["id"]: q for q in client.get("/api/admin/questions", headers=admin).json()}
    assert client.post("/api/student/register", json={"name": "Meera", "email": "meera@example.com", "password": "short"}).status_code == 422
    assert client.post("/api/student/register", json={"name": "Meera", "email": "not-an-email", "password": "longenough1"}).status_code == 422
    reg = client.post("/api/student/register", json={"name": "Meera", "email": "Meera@Example.com", "password": "longenough1"})
    assert reg.status_code == 200
    assert client.post("/api/student/register", json={"name": "Dup", "email": "meera@example.com", "password": "longenough1"}).status_code == 400
    assert client.post("/api/student/login", json={"email": "meera@example.com", "password": "wrongwrong"}).status_code == 401
    tok = client.post("/api/student/login", json={"email": "meera@example.com", "password": "longenough1"}).json()["token"]
    H = {"Authorization": "Bearer " + tok}
    assert client.get("/api/student/me", headers=H).json()["email"] == "meera@example.com"
    assert client.get("/api/student/me").status_code == 401
    assert client.get("/api/student/me", headers=admin).status_code == 401  # an admin token is not a student token
    courses = client.get("/api/student/courses", headers=H).json()
    py = next(c for c in courses if c["name"] == "Python Programming")
    sql = next(c for c in courses if c["name"] == "SQL & Databases")
    # start, resume, finish a Python exam
    e1 = client.post("/api/student/exams", headers=H, json={"course_id": py["id"]}).json()
    e2 = client.post("/api/student/exams", headers=H, json={"course_id": py["id"]}).json()
    assert e2["resumed"] and e2["session_id"] == e1["session_id"]
    sh = {"X-Session-Token": e1["access_token"]}
    st = client.get(f"/api/sessions/{e1['session_id']}", headers=sh).json()
    assert st["course"] == "Python Programming" and st["question"]["subject"] in ("Strings & Text", "Collections & Data Processing")
    assert _finish_exam(client, e1["session_id"], sh, qs) == 6                 # all six Python questions, then the bank is exhausted
    rep = client.get(f"/api/sessions/{e1['session_id']}/report", headers=H).json()  # student token alone is enough
    assert rep["result"]["course_name"] == "Python Programming" and rep["result"]["score"] > 90      # all answers correct
    assert 55 < rep["result"]["ability_score"] < rep["result"]["score"]                             # adaptive estimate is more cautious
    assert rep["result"]["marks_obtained"] > 40 and rep["result"]["marks_total"] == 60 and rep["result"]["grade"] == "A"
    # SQL exam: schema is shown to the candidate, hidden data differs, hard-coded answers fail
    e3 = client.post("/api/student/exams", headers=H, json={"course_id": sql["id"]}).json()
    sh3 = {"X-Session-Token": e3["access_token"]}
    q3 = client.get(f"/api/sessions/{e3['session_id']}", headers=sh3).json()["question"]
    assert "CREATE TABLE employees" in q3["schema"]
    _finish_exam(client, e3["session_id"], sh3, qs)
    mine = client.get("/api/student/results", headers=H).json()
    assert {r["course_name"] for r in mine} == {"Python Programming", "SQL & Databases"}
    # admin sees the records, the summary and the CSV
    res = client.get("/api/admin/results", headers=admin).json()
    assert any(r["student_email"] == "meera@example.com" for r in res)
    only_sql = client.get(f"/api/admin/results?course_id={sql['id']}", headers=admin).json()
    assert only_sql and all(r["course_name"] == "SQL & Databases" for r in only_sql)
    sm = client.get("/api/admin/reports/summary", headers=admin).json()
    assert sm["exams"] >= 2 and sm["students_examined"] >= 1 and sm["avg_score"] > 90 and sum(sm["grades"].values()) == sm["exams"]
    assert any(c["course"] == "Python Programming" for c in sm["by_course"])
    csv_text = client.get("/api/admin/results.csv", headers=admin).text
    assert csv_text.startswith("Student,Email,Course") and "Ability estimate" in csv_text.splitlines()[0] and "meera@example.com" in csv_text
    assert any(s["email"] == "meera@example.com" and s["exams"] == 2 for s in client.get("/api/admin/students", headers=admin).json())
    # a registered student who never sat an exam shows up in the "not taken" list
    client.post("/api/student/register", json={"name": "Idle Student", "email": "idle@example.com", "password": "longenough1"})
    sm2 = client.get("/api/admin/reports/summary", headers=admin).json()
    assert "idle@example.com" in [x["email"] for x in sm2["not_taken"]]


def test_sql_hardcoded_answer_fails_hidden_data(client, admin):
    q = next(q for q in client.get("/api/admin/questions", headers=admin).json() if q["title"] == "High Earners")
    res = sandbox.run_tests("def high_earners(conn):\n    return [['Asha'], ['Ben'], ['Chen']]\n", services.q_dict(Question(**{
        k: v for k, v in q.items() if k in Question.model_fields})), "T0")
    assert [t["passed"] for t in res["tests"]] == [True, False]


def test_mentor_booking_flow(client, admin):
    from datetime import datetime, timedelta, timezone
    def reg(name, email):
        t = client.post("/api/student/register", json={"name": name, "email": email, "password": "longenough1"}).json()["token"]
        return {"Authorization": "Bearer " + t}
    a, b = reg("Ana", "ana@example.com"), reg("Bo", "bo@example.com")
    ms = client.get("/api/student/mentors", headers=a).json()
    assert len(ms) >= 2 and all("free_slots" in m for m in ms)
    sql_id = next(c["id"] for c in client.get("/api/courses").json() if c["name"] == "SQL & Databases")
    assert all(sql_id in m["course_ids"] for m in client.get(f"/api/student/mentors?course_id={sql_id}", headers=a).json())
    mid = ms[0]["id"]
    slots = client.get(f"/api/student/mentors/{mid}/slots", headers=a).json()
    assert slots
    bk = client.post("/api/student/bookings", headers=a, json={"slot_id": slots[0]["id"], "topic": "Arrays help"})
    assert bk.status_code == 200 and bk.json()["meeting_link"].startswith("https://meet.jit.si/") and bk.json()["status"] == "booked"
    # nobody else can take the same slot
    assert client.post("/api/student/bookings", headers=b, json={"slot_id": slots[0]["id"]}).status_code == 409
    assert slots[0]["id"] not in [s["id"] for s in client.get(f"/api/student/mentors/{mid}/slots", headers=b).json()]
    # a student cannot be in two sessions at once: second mentor, identical start time
    mentor2 = client.post("/api/admin/mentors", headers=admin, json={"name": "Clash Mentor", "meeting_url": "https://example.com/room"}).json()
    start = slots[1]["start_at"]
    client.post(f"/api/admin/mentors/{mentor2['id']}/slots/batch", headers=admin, json={"starts": [start]})
    s2 = client.get(f"/api/student/mentors/{mentor2['id']}/slots", headers=a).json()
    first_start = client.get("/api/student/bookings", headers=a).json()[0]["start_at"]
    client.post(f"/api/admin/mentors/{mentor2['id']}/slots/batch", headers=admin, json={"starts": [first_start]})
    clash = client.get(f"/api/student/mentors/{mentor2['id']}/slots", headers=a).json()
    clash_slot = next(s for s in clash if s["start_at"] == first_start)
    assert client.post("/api/student/bookings", headers=a, json={"slot_id": clash_slot["id"]}).status_code == 409
    # custom mentor link is used; too-late bookings are refused
    soon = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    client.post(f"/api/admin/mentors/{mentor2['id']}/slots/batch", headers=admin, json={"starts": [soon]})
    rows = client.get(f"/api/admin/mentors/{mentor2['id']}/slots", headers=admin).json()
    late = next(s for s in rows if not s["booked"] and s["start_at"].startswith(soon[:16].replace("+00:00", "")))
    assert client.post("/api/student/bookings", headers=b, json={"slot_id": late["id"]}).status_code == 400
    ok = client.post("/api/student/bookings", headers=b, json={"slot_id": s2[0]["id"], "topic": "SQL joins"}).json()
    assert ok["meeting_link"] == "https://example.com/room"
    # cancelling frees the slot for someone else; admin can see and complete bookings
    cid = bk.json()["id"]
    assert client.post(f"/api/student/bookings/{cid}/cancel", headers=b).status_code == 404       # not yours
    assert client.post(f"/api/student/bookings/{cid}/cancel", headers=a).json()["status"] == "cancelled"
    again = client.post("/api/student/bookings", headers=b, json={"slot_id": slots[0]["id"]})
    assert again.status_code == 200
    allb = client.get("/api/admin/bookings", headers=admin).json()
    assert {x["student_name"] for x in allb} >= {"Ana", "Bo"}
    done = client.put(f"/api/admin/bookings/{again.json()['id']}", headers=admin, json={"status": "completed"}).json()
    assert done["status"] == "completed"
    assert client.delete(f"/api/admin/slots/{slots[0]['id']}", headers=admin).status_code == 400   # booked slot cannot be deleted


def test_score_method_setting_and_weak_candidate_scores_low(client, admin):
    qs = {q["id"]: q for q in client.get("/api/admin/questions", headers=admin).json()}
    r = client.post("/api/sessions", json={"name": "Weak", "course_id": 2}).json()
    h = {"X-Session-Token": r["access_token"]}
    fin = False
    while not fin:
        q = client.get(f"/api/sessions/{r['session_id']}", headers=h).json()["question"]
        stub = f"def {qs[q['id']]['function_name']}(*a):\n    return None\n"
        fin = client.post(f"/api/sessions/{r['session_id']}/submit", headers=h, json={"question_id": q["id"], "code": stub}).json()["finished"]
    res = client.get(f"/api/sessions/{r['session_id']}/report", headers=h).json()["result"]
    assert res["score"] < 20 and res["grade"] == "F"
    assert client.put("/api/admin/settings", headers=admin, json={"score_method": "bogus"}).status_code == 400
