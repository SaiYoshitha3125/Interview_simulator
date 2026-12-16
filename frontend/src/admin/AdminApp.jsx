import { useEffect, useMemo, useState } from "react";
import { Link, NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import CommandPalette, { CommandButton } from "../components/CommandPalette.jsx";
import { Icon } from "../components/Icons.jsx";
import { Alert, Field } from "../components/ui.jsx";
import { ThemeToggle } from "../theme.jsx";
import Bookings from "./Bookings.jsx";
import Calibration from "./Calibration.jsx";
import Courses from "./Courses.jsx";
import Dashboard from "./Dashboard.jsx";
import Invites from "./Invites.jsx";
import LiveInterviews from "./LiveInterviews.jsx";
import Mentors from "./Mentors.jsx";
import MentorRoom from "../pages/MentorRoom.jsx";
import MLAnalytics from "./MLAnalytics.jsx";
import Questions from "./Questions.jsx";
import Reports from "./Reports.jsx";
import SessionDetail from "./SessionDetail.jsx";
import Sessions from "./Sessions.jsx";
import Settings from "./Settings.jsx";
import Students from "./Students.jsx";
import Subjects from "./Subjects.jsx";

const NAV_GROUPS = [
  ["Overview", [
    ["", "Dashboard", "dashboard"],
    ["live-interviews", "Live interviews", "video"],
    ["sessions", "Sessions", "sessions"],
  ]],
  ["AI & Analytics", [
    ["ml-models", "ML & Skillset", "ml"],
    ["calibration", "IRT Calibration", "calibration"],
    ["reports", "Reports", "reports"],
  ]],
  ["Learning Bank", [
    ["courses", "Courses", "courses"],
    ["subjects", "Subjects", "subjects"],
    ["questions", "Questions", "questions"],
    ["mentors", "Mentors", "mentors"],
    ["bookings", "Bookings", "bookings"],
  ]],
  ["Access & System", [
    ["results-students", "Students", "students"],
    ["invites", "Invites", "invites"],
    ["settings", "Settings", "settings"],
  ]],
];

function Login({ onDone }) {
  const [f, setF] = useState({ username: "admin", password: "" });
  const [err, setErr] = useState("");
  async function go(e) {
    e.preventDefault();
    try { const r = await api.admin.login(f); localStorage.setItem("admin_token", r.token); onDone(); } catch (x) { setErr(x.message); }
  }
  return (
    <div className="auth-sanctuary-page">
      <div className="sanctuary-nav-wrap">
        <header className="sanctuary-nav">
          <BrandLogo badge="Admin" />
          <div className="sanctuary-nav-links">
            <Link to="/" className="sanctuary-nav-link">Home</Link>
            <Link to="/mentor" className="sanctuary-nav-link">Mentor</Link>
            <Link to="/admin" className="sanctuary-nav-link active">Admin</Link>
          </div>
          <div className="sanctuary-nav-actions">
            <ThemeToggle />
          </div>
        </header>
      </div>
      <div className="auth-sanctuary-center">
        <form className="sketch-card sketch-card-accent form auth-sanctuary-box" onSubmit={go}>
          <span className="sketch-note-tag">03 · GOVERNANCE CONSOLE</span>
          <h2 style={{ marginTop: 0 }}>Admin sign in</h2>
          <Field label="Username"><input value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></Field>
          <Field label="Password"><input type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoFocus /></Field>
          <Alert>{err}</Alert>
          <button className="primary" style={{ marginTop: 6 }}>Sign in →</button>
          <small className="muted" style={{ marginTop: 10 }}><Link to="/">← Back to Home / Student login</Link> · <Link to="/mentor">Mentor portal</Link></small>
        </form>
      </div>
    </div>
  );
}

export default function AdminApp() {
  const [authed, setAuthed] = useState(!!localStorage.getItem("admin_token"));
  const nav = useNavigate();

  useEffect(() => {
    const h = () => { localStorage.removeItem("admin_token"); setAuthed(false); };
    window.addEventListener("admin-expired", h);
    return () => window.removeEventListener("admin-expired", h);
  }, []);

  const cmdActions = useMemo(
    () => NAV_GROUPS.flatMap(([group, items]) => items.map(([to, label, icon]) => ({ label, group, icon, to: "/admin/" + to }))),
    [],
  );

  if (!authed) return <Login onDone={() => setAuthed(true)} />;

  return (
    <div className="admin">
      <CommandPalette actions={cmdActions} />
      <nav className="side">
        <div className="row between" style={{ padding: "2px 2px 10px" }}>
          <BrandLogo badge="Admin" compact />
        </div>
        <CommandButton />

        {NAV_GROUPS.map(([group, items]) => (
          <div key={group}>
            <div className="side-group">{group}</div>
            {items.map(([to, label, icon]) => (
              <NavLink key={to} to={"/admin/" + to} end={to === ""} className={({ isActive }) => (isActive ? "active" : "")}>
                <Icon name={icon} size={15} />
                <span>{label}</span>
              </NavLink>
            ))}
          </div>
        ))}

        <div className="bottom">
          <ThemeToggle />
          <button className="ghost" onClick={() => { localStorage.removeItem("admin_token"); setAuthed(false); nav("/admin"); }}>Sign out</button>
        </div>
      </nav>
      <section className="content">
        <Routes>
          <Route index element={<Dashboard />} />
          <Route path="live-interviews" element={<LiveInterviews />} />
          <Route path="reports" element={<Reports />} />
          <Route path="results-students" element={<Students />} />
          <Route path="sessions" element={<Sessions />} />
          <Route path="sessions/:id" element={<SessionDetail />} />
          <Route path="courses" element={<Courses />} />
          <Route path="subjects" element={<Subjects />} />
          <Route path="questions" element={<Questions />} />
          <Route path="mentors" element={<Mentors />} />
          <Route path="bookings" element={<Bookings />} />
          <Route path="bookings/:id/room" element={<MentorRoom mode="admin" />} />
          <Route path="invites" element={<Invites />} />
          <Route path="ml-models" element={<MLAnalytics />} />
          <Route path="calibration" element={<Calibration />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/admin" replace />} />
        </Routes>
      </section>
    </div>
  );
}
