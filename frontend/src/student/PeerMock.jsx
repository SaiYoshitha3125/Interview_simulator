import Editor from "@monaco-editor/react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import LiveChatPanel from "../components/LiveChatPanel.jsx";
import { SkillBars } from "../components/SkillPanel.jsx";
import VideoCallPanel from "../components/VideoCallPanel.jsx";
import WhiteboardPanel from "../components/WhiteboardPanel.jsx";
import { Alert, Field, fmtDate, useLoad } from "../components/ui.jsx";
import { useLiveRoom } from "../hooks/useLiveRoom.js";
import { defineMonacoThemes, useTheme } from "../theme.jsx";

function HostRoom({ code, me, onBack }) {
  const theme = useTheme();
  const { data: d, error, reload } = useLoad(() => api.student.peerHostView(code), [code], 6000);
  const [tab, setTab] = useState("code");
  const authParams = useMemo(() => ({ student_token: localStorage.getItem("student_token") || "" }), []);
  const sid = d?.session?.id;
  const room = useLiveRoom({
    kind: "session", id: sid, role: "interviewer", authParams, enabled: Boolean(sid),
    onSessionUpdate: () => reload(),
  });

  if (error) return <Alert>{error}</Alert>;
  if (!d) return <p className="muted">Loading peer mock room…</p>;
  if (!d.ready) {
    return (
      <div className="card">
        <button className="ghost" onClick={onBack}>← All peer rooms</button>
        <h2>Waiting for your peer to join…</h2>
        <p>Share this room code with your partner (they enter it on <strong>Peer Mock</strong>):</p>
        <p><code style={{ fontSize: "1.4rem", padding: "6px 14px" }}>{code}</code></p>
        <button onClick={reload}>Check if peer joined</button>
      </div>
    );
  }

  const liveText = (room.liveCode || d.live_code || {}).code || "";
  return (
    <div>
      <div className="row between">
        <button className="ghost" onClick={onBack}>← All peer rooms</button>
        <div className="tabs" style={{ margin: 0 }}>
          <button className={tab === "code" ? "on" : ""} onClick={() => setTab("code")}>Live Code</button>
          <button className={tab === "board" ? "on" : ""} onClick={() => setTab("board")}>Shared Whiteboard</button>
        </div>
      </div>
      <h2>Peer Mock Interviewer: {d.session.candidate_name} <span className="tag open">{code}</span></h2>

      <div className="live-stage">
        <div className="card live-code-card">
          {tab === "code" ? (
            <>
              <h3 style={{ marginTop: 0 }}>{d.current_question?.title || "Waiting for question"}</h3>
              <div className="live-editor-box">
                <Editor height="340px" defaultLanguage="python" theme={theme === "dark" ? "sim-dark" : "sim-light"} beforeMount={defineMonacoThemes}
                        value={liveText} options={{ readOnly: true, domReadOnly: true, minimap: { enabled: false }, fontSize: 13, automaticLayout: true }} />
              </div>
            </>
          ) : (
            <WhiteboardPanel room={room} height={320} />
          )}
        </div>
        <div className="live-comm-col">
          <div className="card" style={{ margin: 0 }}><VideoCallPanel room={room} selfLabel={me.name + " (Peer Host)"} compact /></div>
          <div className="card live-chat-card" style={{ margin: 0 }}>
            <h3 style={{ marginTop: 0 }}>Peer Chat</h3>
            <LiveChatPanel messages={room.messages} onSend={room.sendChat} selfRole="interviewer" disabled={!room.connected} />
          </div>
        </div>
      </div>

      {d.ml_analysis?.copilot && (
        <div className="card">
          <h3>AI Co-Pilot Questions to Ask Your Peer</h3>
          <ul className="copilot-list">
            {(d.ml_analysis.copilot.suggested_followups || []).map((p, i) => <li key={i}><strong>{p.category}:</strong> {p.prompt}</li>)}
          </ul>
        </div>
      )}
      <div className="card"><h3>Candidate Live Skill Profile</h3><SkillBars skills={d.beliefs || []} /></div>
    </div>
  );
}

export default function PeerMock({ me }) {
  const nav = useNavigate();
  const courses = useLoad(() => api.courses(), []);
  const rooms = useLoad(() => api.student.peerRooms(), []);
  const [courseId, setCourseId] = useState("");
  const [joinCode, setJoinCode] = useState("");
  const [hostCode, setHostCode] = useState(null);
  const [err, setErr] = useState("");

  if (hostCode) return <HostRoom code={hostCode} me={me} onBack={() => { setHostCode(null); rooms.reload(); }} />;

  async function create() {
    setErr("");
    try {
      const cid = Number(courseId || courses.data?.[0]?.id || 0);
      const pr = await api.student.createPeerRoom(cid);
      rooms.reload();
      setHostCode(pr.code);
    } catch (e) { setErr(e.message); }
  }

  async function join(e) {
    e.preventDefault();
    setErr("");
    try {
      const r = await api.student.joinPeerRoom(joinCode);
      localStorage.setItem("st_" + r.session_id, r.access_token);
      nav("/interview/" + r.session_id);
    } catch (ex) { setErr(ex.message); }
  }

  return (
    <>
      <h1>Peer Mock Interviews</h1>
      <p className="muted">Practice live with a classmate: one student acts as the Interviewer (with live code, AI Co-Pilot prompts, video call &amp; whiteboard) while the other solves adaptive coding questions.</p>
      <Alert>{err}</Alert>

      <div className="grid two">
        <div className="card">
          <h3>Host a Peer Mock (Act as Interviewer)</h3>
          <Field label="Course track">
            <select value={courseId} onChange={(e) => setCourseId(e.target.value)}>
              {(courses.data || []).map((c) => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
            </select>
          </Field>
          <button className="primary" onClick={create}>Create peer room &amp; get code</button>
        </div>

        <form className="card" onSubmit={join}>
          <h3>Join a Peer Mock (Act as Candidate)</h3>
          <Field label="Room code"><input value={joinCode} onChange={(e) => setJoinCode(e.target.value)} placeholder="e.g. PEER-A1B2C3" /></Field>
          <button className="primary" disabled={!joinCode.trim()}>Join &amp; start interview</button>
        </form>
      </div>

      <div className="card">
        <h3>My Peer Mock Rooms</h3>
        <table>
          <thead><tr><th>Code</th><th>Course</th><th>Role</th><th>Partner</th><th>Status</th><th>Created</th><th /></tr></thead>
          <tbody>
            {(rooms.data || []).length === 0 && <tr><td colSpan={7} className="muted">No peer rooms yet.</td></tr>}
            {(rooms.data || []).map((r) => (
              <tr key={r.id}>
                <td><code>{r.code}</code></td>
                <td>{r.course}</td>
                <td><span className="tag open">{r.role === "host" ? "Interviewer" : "Candidate"}</span></td>
                <td>{r.role === "host" ? (r.guest_name || "Waiting…") : r.host_name}</td>
                <td><span className={"tag " + r.status}>{r.status}</span></td>
                <td>{fmtDate(r.created_at)}</td>
                <td>
                  {r.role === "host" ? (
                    <button className="primary small-btn" onClick={() => setHostCode(r.code)}>Open host view</button>
                  ) : r.interview_session_id ? (
                    <button className="primary small-btn" onClick={() => nav("/interview/" + r.interview_session_id)}>Resume</button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
