"""End-to-end tests for live code streaming, live chat, WebRTC signaling, in-app mentor rooms, and scheduled live interviews."""
from datetime import datetime, timedelta, timezone

import pytest


def _drain_until(ws, target_type: str, max_reads: int = 12):
    """Read WS JSON frames until one matches target_type."""
    seen = []
    for _ in range(max_reads):
        msg = ws.receive_json()
        seen.append(msg)
        if msg.get("type") == target_type:
            return msg
    raise AssertionError(f"Did not receive '{target_type}'. Saw: {[m.get('type') for m in seen]}")


def test_websocket_live_code_chat_and_webrtc_signaling(client, admin):
    admin_tok = admin["Authorization"].split(" ", 1)[1]
    r = client.post("/api/sessions", json={"name": "Live Coder", "email": "livecoder@example.com"})
    assert r.status_code == 200
    sid, tok = r.json()["session_id"], r.json()["access_token"]
    ch = {"X-Session-Token": tok}
    q = client.get(f"/api/sessions/{sid}", headers=ch).json()["question"]

    # Unauthorized WS connection is rejected
    with pytest.raises(Exception):
        with client.websocket_connect(f"/api/ws/sessions/{sid}?token=wrong"):
            pass

    with client.websocket_connect(f"/api/ws/sessions/{sid}?admin_token={admin_tok}&name=Alice") as ws_int:
        init_int = _drain_until(ws_int, "init")
        assert init_int["role"] == "interviewer"
        assert init_int["name"] == "Alice"
        int_peer_id = init_int["peer_id"]

        with client.websocket_connect(f"/api/ws/sessions/{sid}?token={tok}") as ws_cand:
            init_cand = _drain_until(ws_cand, "init")
            assert init_cand["role"] == "candidate"
            cand_peer_id = init_cand["peer_id"]
            assert len(init_cand["participants"]) == 2

            # Interviewer receives presence update showing candidate online
            pres = _drain_until(ws_int, "presence")
            assert {p["role"] for p in pres["participants"]} == {"interviewer", "candidate"}

            # 1. Live code typing stream + cursor sync
            typed = f"def {q['function_name']}(*args):\n    # typing live\n    return 42\n"
            ws_cand.send_json({
                "type": "code_update",
                "question_id": q["id"],
                "code": typed,
                "cursor_line": 3,
                "cursor_col": 14,
                "persist": True,
            })
            upd = _drain_until(ws_int, "code_update")
            assert upd["code"] == typed
            assert upd["cursor_line"] == 3 and upd["cursor_col"] == 14

            # Verify live code persisted to DB & readable via REST detail/live-code
            live_rest = client.get(f"/api/admin/sessions/{sid}/live-code", headers=admin).json()
            assert live_rest["code"] == typed
            assert live_rest["cursor_line"] == 3

            # 2. Bidirectional live chat over WS + persistence
            ws_int.send_json({"type": "chat_message", "text": "Walk me through your approach!"})
            c_msg = _drain_until(ws_cand, "chat_message")["message"]
            i_msg = _drain_until(ws_int, "chat_message")["message"]
            assert c_msg["text"] == "Walk me through your approach!" and c_msg["sender_role"] == "interviewer"
            assert i_msg["id"] == c_msg["id"]

            ws_cand.send_json({"type": "chat_message", "text": "Sure, I will use a hash map."})
            i_reply = _drain_until(ws_int, "chat_message")["message"]
            _drain_until(ws_cand, "chat_message")
            assert i_reply["text"] == "Sure, I will use a hash map." and i_reply["sender_role"] == "candidate"

            # Verify REST chat history matches for both sides
            cand_hist = client.get(f"/api/sessions/{sid}/chat", headers=ch).json()
            adm_hist = client.get(f"/api/admin/sessions/{sid}/chat", headers=admin).json()
            assert [m["text"] for m in cand_hist] == ["Walk me through your approach!", "Sure, I will use a hash map."]
            assert len(adm_hist) == 2

            # 3. In-app WebRTC video/audio signaling relay
            ws_int.send_json({"type": "call_join", "media_state": {"audio": True, "video": True, "screen": False}})
            cj = _drain_until(ws_cand, "call_join")
            assert cj["from"] == int_peer_id and cj["media_state"]["video"] is True

            ws_cand.send_json({"type": "call_join", "media_state": {"audio": True, "video": False, "screen": False}})
            cj2 = _drain_until(ws_int, "call_join")
            assert cj2["from"] == cand_peer_id and cj2["media_state"]["audio"] is True

            ws_int.send_json({"type": "rtc_offer", "to": cand_peer_id, "data": {"type": "offer", "sdp": "v=0-offer"}})
            offer = _drain_until(ws_cand, "rtc_offer")
            assert offer["from"] == int_peer_id and offer["data"]["sdp"] == "v=0-offer"

            ws_cand.send_json({"type": "rtc_answer", "to": int_peer_id, "data": {"type": "answer", "sdp": "v=0-answer"}})
            ans = _drain_until(ws_int, "rtc_answer")
            assert ans["from"] == cand_peer_id and ans["data"]["sdp"] == "v=0-answer"

            ws_int.send_json({"type": "rtc_ice", "to": cand_peer_id, "data": {"candidate": "candidate:1"}})
            ice = _drain_until(ws_cand, "rtc_ice")
            assert ice["data"]["candidate"] == "candidate:1"

            ws_cand.send_json({"type": "media_state", "media_state": {"audio": False, "video": False, "screen": True}})
            ms = _drain_until(ws_int, "media_state")
            assert ms["media_state"]["screen"] is True and ms["media_state"]["audio"] is False

            ws_cand.send_json({"type": "call_leave"})
            cl = _drain_until(ws_int, "call_leave")
            assert cl["from"] == cand_peer_id


def test_scheduled_live_interview_for_student_and_guest(client, admin):
    # Register a student
    reg = client.post("/api/student/register", json={"name": "Priya", "email": "priya@example.com", "password": "longenough1"}).json()
    sh = {"Authorization": "Bearer " + reg["token"]}
    st_id = reg["student"]["id"]
    py = next(c for c in client.get("/api/courses").json() if c["name"] == "Python Programming")

    # 1. Schedule a live coding interview 2 hours in the future for registered student
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    created = client.post("/api/admin/live-interviews", headers=admin, json={
        "student_id": st_id,
        "course_id": py["id"],
        "interviewer_name": "Dr. Rivera",
        "scheduled_at": future,
        "duration_min": 45,
        "max_questions": 2,
        "notes": "Live Python pairing",
    })
    assert created.status_code == 200, created.text
    si = created.json()
    assert si["join_code"].startswith("LIVE-")
    assert si["status"] == "scheduled"
    assert si["interviewer_name"] == "Dr. Rivera"
    assert si["can_join_now"] is False

    # Student sees it in their scheduled interviews, cannot join 2 hours early before interviewer opens it
    mine = client.get("/api/student/live-interviews", headers=sh).json()
    assert any(x["id"] == si["id"] for x in mine)
    assert client.post(f"/api/student/live-interviews/{si['id']}/join", headers=sh).status_code == 400

    # Admin/Interviewer opens watch room -> creates live proctored InterviewSession and unlocks candidate join
    launch = client.post(f"/api/admin/live-interviews/{si['id']}/launch", headers=admin)
    assert launch.status_code == 200
    sid = launch.json()["session_id"]
    assert launch.json()["interview"]["status"] == "live"

    # Candidate can now join straight into the same session
    joined = client.post(f"/api/student/live-interviews/{si['id']}/join", headers=sh)
    assert joined.status_code == 200 and joined.json()["session_id"] == sid
    sess_h = {"X-Session-Token": joined.json()["access_token"]}
    st = client.get(f"/api/sessions/{sid}", headers=sess_h).json()
    assert st["is_live_proctored"] is True and st["interviewer_name"] == "Dr. Rivera" and st["n_max"] == 2

    # Finish the 2-question live interview -> ScheduledInterview automatically moves to completed
    qs = {q["id"]: q for q in client.get("/api/admin/questions", headers=admin).json()}
    for _ in range(2):
        cur = client.get(f"/api/sessions/{sid}", headers=sess_h).json()
        q = cur["question"]
        sub = client.post(f"/api/sessions/{sid}/submit", headers=sess_h,
                          json={"question_id": q["id"], "code": qs[q["id"]]["reference_solution"]}).json()
        if sub["finished"]:
            break
    all_si = client.get("/api/admin/live-interviews", headers=admin).json()
    updated_si = next(x for x in all_si if x["id"] == si["id"])
    assert updated_si["status"] == "completed"

    # 2. Schedule a live coding interview starting in 5 minutes for an external guest candidate via join_code
    soon = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    g_si = client.post("/api/admin/live-interviews", headers=admin, json={
        "candidate_name": "Guest Dev",
        "candidate_email": "guestdev@example.com",
        "course_id": py["id"],
        "interviewer_name": "Sam",
        "scheduled_at": soon,
        "duration_min": 30,
    }).json()
    lobby = client.get(f"/api/live/{g_si['join_code']}").json()
    assert lobby["candidate_name"] == "Guest Dev" and "candidate_email" not in lobby and lobby["can_join_now"] is True
    g_join = client.post(f"/api/live/{g_si['join_code']}/join")
    assert g_join.status_code == 200 and g_join.json()["session_id"]


def test_student_booked_live_interview_and_in_app_mentor_room(client, admin):
    admin_tok = admin["Authorization"].split(" ", 1)[1]
    reg = client.post("/api/student/register", json={"name": "Devon", "email": "devon@example.com", "password": "longenough1"}).json()
    st_tok = reg["token"]
    sh = {"Authorization": "Bearer " + st_tok}

    mentors = client.get("/api/student/mentors", headers=sh).json()
    mid = mentors[0]["id"]
    slots = client.get(f"/api/student/mentors/{mid}/slots", headers=sh).json()
    assert len(slots) >= 2

    # Book slot 0 as a live_interview
    bk_live = client.post("/api/student/bookings", headers=sh, json={
        "slot_id": slots[0]["id"],
        "topic": "Mock coding interview",
        "session_type": "live_interview",
    })
    assert bk_live.status_code == 200, bk_live.text
    b1 = bk_live.json()
    assert b1["session_type"] == "live_interview" and b1["course_id"] is not None

    # Admin launches the live interview watch room for this booking -> student can join immediately
    adm_launch = client.post(f"/api/admin/bookings/{b1['id']}/launch", headers=admin)
    assert adm_launch.status_code == 200
    sid = adm_launch.json()["session_id"]

    st_launch = client.post(f"/api/student/bookings/{b1['id']}/launch", headers=sh)
    assert st_launch.status_code == 200 and st_launch.json()["session_id"] == sid

    # Book slot 1 as a regular mentor_chat and verify in-app booking room WebSocket (chat + WebRTC)
    b2 = client.post("/api/student/bookings", headers=sh, json={
        "slot_id": slots[1]["id"],
        "topic": "Career Q&A",
        "session_type": "mentor_chat",
    }).json()
    assert b2["session_type"] == "mentor_chat"
    assert client.post(f"/api/student/bookings/{b2['id']}/launch", headers=sh).status_code == 400

    with client.websocket_connect(f"/api/ws/bookings/{b2['id']}?admin_token={admin_tok}") as ws_m:
        _drain_until(ws_m, "init")
        with client.websocket_connect(f"/api/ws/bookings/{b2['id']}?student_token={st_tok}") as ws_s:
            _drain_until(ws_s, "init")
            ws_s.send_json({"type": "chat_message", "text": "Hi mentor, ready for our in-app video call!"})
            got = _drain_until(ws_m, "chat_message")["message"]
            assert got["text"] == "Hi mentor, ready for our in-app video call!"
            ws_m.send_json({"type": "call_join", "media_state": {"audio": True, "video": True, "screen": False}})
            cj = _drain_until(ws_s, "call_join")
            assert cj["media_state"]["video"] is True

    # Persisted chat readable over REST
    bchat = client.get(f"/api/student/bookings/{b2['id']}/chat", headers=sh).json()
    assert len(bchat) == 1 and bchat[0]["text"] == "Hi mentor, ready for our in-app video call!"
