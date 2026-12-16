import Editor from "@monaco-editor/react";
import { useEffect, useMemo, useState } from "react";
import { Link, NavLink, Navigate, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import CommandPalette, { CommandButton } from "../components/CommandPalette.jsx";
import LiveChatPanel from "../components/LiveChatPanel.jsx";
import ReplayPlayer from "../components/ReplayPlayer.jsx";
import { SkillBars } from "../components/SkillPanel.jsx";
import SkillsetPanel from "../components/SkillsetPanel.jsx";
import VideoCallPanel from "../components/VideoCallPanel.jsx";
import WhiteboardPanel from "../components/WhiteboardPanel.jsx";
import { Alert, Field, fmtDate, useLoad } from "../components/ui.jsx";
import { useLiveRoom } from "../hooks/useLiveRoom.js";
import { defineMonacoThemes, ThemeToggle, useTheme } from "../theme.jsx";

function MentorLogin({ onDone }) {
  const [f, setF] = useState({ email: "aarav@mentor.local", password: "" });
  const [err, setErr] = useState("");
  async function go(e) {
    e.preventDefault();
    setErr("");
    try {
      const r = await api.mentor.login(f);
      localStorage.setItem("mentor_token", r.token);
      onDone(r.mentor);
    } catch (x) { setErr(x.message); }
  }
  return (
    <div className="auth-sanctuary-page">
      <div className="sanctuary-nav-wrap">
        <header className="sanctuary-nav">
          <BrandLogo badge="Mentor" />
          <div className="sanctuary-nav-links">
            <Link to="/" className="sanctuary-nav-link">Home</Link>
            <Link to="/mentor" className="sanctuary-nav-link active">Mentor</Link>
            <Link to="/admin" className="sanctuary-nav-link">Admin</Link>
          </div>
          <div className="sanctuary-nav-actions">
            <ThemeToggle />
          </div>
        </header>
      </div>
      <div className="auth-sanctuary-center">
        <form className="sketch-card sketch-card-accent form auth-sanctuary-box" onSubmit={go}>
          <span className="sketch-note-tag">02 · INTERVIEWER WORKSPACE</span>
          <h2 style={{ marginTop: 0 }}>Mentor Portal Sign In</h2>
          <p className="muted" style={{ marginTop: 0 }}>Role-scoped access to your assigned students, bookings, and live coding interviews.</p>
          <Field label="Mentor Email"><input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Password" hint="Sample mentors default to: mentor123"><input type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoFocus /></Field>
          <Alert>{err}</Alert>
          <button className="primary" style={{ marginTop: 6 }}>Sign in as Mentor →</button>
          <small className="muted" style={{ marginTop: 10 }}><Link to="/">← Back to Home / Student login</Link> · <Link to="/admin">Admin console</Link></small>
        </form>
      </div>
    </div>
  );
}

function MentorDashboard({ me }) {
  const nav = useNavigate();
  const bookings = useLoad(() => api.mentor.bookings(), []);
  const live = useLoad(() => api.mentor.liveInterviews(), []);
  const [err, setErr] = useState("");

  async function launchBooking(id) {
    setErr("");
    try {
      const r = await api.mentor.launchBooking(id);
      nav(`/mentor/sessions/${r.session_id}`);
    } catch (e) { setErr(e.message); }
  }
  async function launchLive(id) {
    setErr("");
    try {
      const r = await api.mentor.launchLiveInterview(id);
      nav(`/mentor/sessions/${r.session_id}`);
    } catch (e) { setErr(e.message); }
  }

  return (
    <div className="page wide-page">
      <h1>Welcome, {me.name}</h1>
      <p className="muted">{me.bio || "Mentor workspace — strictly scoped to your assigned bookings and live interviews."}</p>
      <Alert>{err || bookings.error || live.error}</Alert>

      <div className="card">
        <h3>My Assigned Live Coding Interviews</h3>
        <table>
          <thead><tr><th>Candidate</th><th>Course</th><th>Scheduled</th><th>Status</th><th /></tr></thead>
          <tbody>
            {(live.data || []).length === 0 && <tr><td colSpan={5} className="muted">No live coding interviews assigned to you yet.</td></tr>}
            {(live.data || []).map((si) => (
              <tr key={si.id}>
                <td><strong>{si.candidate_name}</strong><br /><small className="muted">{si.candidate_email}</small></td>
                <td>{si.course}</td>
                <td>{fmtDate(si.scheduled_at)}</td>
                <td><span className={"tag " + si.status}>{si.status}</span></td>
                <td>
                  {si.session_id ? (
                    <Link className="button primary small-btn" to={`/mentor/sessions/${si.session_id}`}>Open live room</Link>
                  ) : si.status !== "cancelled" ? (
                    <button className="primary small-btn" onClick={() => launchLive(si.id)}>Start &amp; open room</button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h3>My Student Bookings</h3>
        <table>
          <thead><tr><th>Student</th><th>Type</th><th>When</th><th>Topic</th><th>Status</th><th /></tr></thead>
          <tbody>
            {(bookings.data || []).length === 0 && <tr><td colSpan={6} className="muted">No bookings yet.</td></tr>}
            {(bookings.data || []).map((b) => (
              <tr key={b.id}>
                <td><strong>{b.student_name}</strong><br /><small className="muted">{b.student_email}</small></td>
                <td><span className="tag open">{b.session_type === "live_interview" ? "Live coding" : "Mentor chat"}</span></td>
                <td>{fmtDate(b.start_at)}</td>
                <td>{b.topic || b.course || "—"}</td>
                <td><span className={"tag " + b.status}>{b.status}</span></td>
                <td>
                  {b.session_type === "live_interview" ? (
                    b.interview_session_id ? (
                      <Link className="button primary small-btn" to={`/mentor/sessions/${b.interview_session_id}`}>Open live room</Link>
                    ) : b.status === "booked" ? (
                      <button className="primary small-btn" onClick={() => launchBooking(b.id)}>Launch live interview</button>
                    ) : null
                  ) : (
                    b.meeting_link && <a className="button small-btn" href={b.meeting_link} target="_blank" rel="noreferrer">Open meeting link</a>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function MentorSessionView({ me }) {
  const { id } = useParams();
  const theme = useTheme();
  const { data: d, error, reload } = useLoad(() => api.mentor.session(id), [id], 15000);
  const ml = useLoad(() => api.mentor.sessionMl(id), [id], 15000);
  const replay = useLoad(() => api.mentor.sessionReplay(id), [id]);
  const [tab, setTab] = useState("code"); // code | whiteboard | replay

  const authParams = useMemo(() => ({ mentor_token: localStorage.getItem("mentor_token") || "" }), []);
  const isActive = d?.session?.status === "active";
  const room = useLiveRoom({
    kind: "session", id, role: "interviewer", authParams, enabled: Boolean(d && isActive),
    onSessionUpdate: () => { reload(); ml.reload(); replay.reload(); },
  });

  if (error) return <div className="page"><Alert>{error}</Alert></div>;
  if (!d) return <div className="page muted">Loading assigned interview…</div>;

  const liveCode = (room.liveCode || d.live_code || {}).code || "";
  return (
    <div className="page wide-page">
      <Link to="/mentor">← Back to my interviews</Link>
      <div className="row between" style={{ marginTop: 6 }}>
        <h1>{d.session.candidate_name} <span className={"tag " + d.session.status}>{d.session.status}</span></h1>
        <div className="tabs" style={{ margin: 0 }}>
          {[["code", "Live Editor"], ["whiteboard", "Whiteboard"], ["replay", "Session Replay DVR"]].map(([k, l]) => (
            <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>
          ))}
        </div>
      </div>

      <div className="live-stage">
        <div className="card live-code-card">
          {tab === "code" && (
            <>
              <h3 style={{ marginTop: 0 }}>Live Code{d.current_question ? `: ${d.current_question.title}` : ""}</h3>
              <div className="live-editor-box">
                <Editor height="360px" defaultLanguage="python" theme={theme === "dark" ? "sim-dark" : "sim-light"} beforeMount={defineMonacoThemes}
                        value={liveCode} options={{ readOnly: true, domReadOnly: true, minimap: { enabled: false }, fontSize: 13, automaticLayout: true }} />
              </div>
            </>
          )}
          {tab === "whiteboard" && <WhiteboardPanel room={room} height={330} />}
          {tab === "replay" && <ReplayPlayer replay={replay.data} />}
        </div>

        <div className="live-comm-col">
          {isActive && (
            <div className="card" style={{ margin: 0 }}>
              <VideoCallPanel room={room} selfLabel={me.name} compact />
            </div>
          )}
          <div className="card live-chat-card" style={{ margin: 0 }}>
            <h3 style={{ marginTop: 0 }}>Live Chat</h3>
            <LiveChatPanel messages={isActive ? room.messages : d.chat} onSend={room.sendChat} selfRole="interviewer" disabled={!room.connected} />
          </div>
        </div>
      </div>

      {ml.data?.copilot && (
        <div className="card">
          <h3>AI Interviewer Co-Pilot Probes</h3>
          <ul className="copilot-list">
            {(ml.data.copilot.suggested_followups || []).map((p, i) => <li key={i}><strong>{p.category}:</strong> {p.prompt}</li>)}
          </ul>
        </div>
      )}

      <div className="card"><h3>Adaptive Skill Estimate</h3><SkillBars skills={d.beliefs || []} /></div>
      {ml.data && <SkillsetPanel ml={ml.data} showIntegrity showMultivariate />}
    </div>
  );
}

export default function MentorApp() {
  const [me, setMe] = useState(null);
  const [checked, setChecked] = useState(false);
  const nav = useNavigate();

  useEffect(() => {
    const h = () => { localStorage.removeItem("mentor_token"); setMe(null); };
    window.addEventListener("mentor-expired", h);
    if (localStorage.getItem("mentor_token")) {
      api.mentor.me().then(setMe).catch(() => localStorage.removeItem("mentor_token")).finally(() => setChecked(true));
    } else {
      setChecked(true);
    }
    return () => window.removeEventListener("mentor-expired", h);
  }, []);

  const cmdActions = useMemo(() => [
    { label: "My Interviews & Bookings", group: "Mentor", icon: "dashboard", to: "/mentor" },
  ], []);

  if (!checked) return <div className="center muted">Loading…</div>;
  if (!me) return <MentorLogin onDone={setMe} />;

  return (
    <>
      <CommandPalette actions={cmdActions} />
      <header className="topnav">
        <BrandLogo badge="Mentor" compact />
        <nav className="topnav-links" aria-label="Mentor navigation">
          <NavLink to="/mentor" end className={({ isActive }) => "nav" + (isActive ? " active" : "")}>My Interviews &amp; Bookings</NavLink>
        </nav>
        <span className="spacer" />
        <CommandButton />
        <span className="tag open">{me.name}</span>
        <ThemeToggle />
        <button className="ghost" onClick={() => { localStorage.removeItem("mentor_token"); setMe(null); nav("/mentor"); }}>Sign out</button>
      </header>
      <Routes>
        <Route index element={<MentorDashboard me={me} />} />
        <Route path="sessions/:id" element={<MentorSessionView me={me} />} />
        <Route path="*" element={<Navigate to="/mentor" replace />} />
      </Routes>
    </>
  );
}
