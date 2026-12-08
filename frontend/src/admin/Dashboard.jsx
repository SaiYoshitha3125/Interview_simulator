import { Link } from "react-router-dom";
import { api } from "../api.js";
import { SkeletonCards } from "../components/Effects.jsx";
import { Icon } from "../components/Icons.jsx";
import { Alert, fmtDate, useLoad } from "../components/ui.jsx";

export default function Dashboard() {
  const { data: s, error } = useLoad(() => api.admin.get("/stats"), [], 8000);
  const recent = useLoad(() => api.admin.get("/sessions"), [], 15000);

  const cards = s ? [
    ["Registered students", s.students],
    ["Exams completed", s.exams_taken],
    ["Active interviews", s.active_sessions],
    ["Scheduled live", s.scheduled_interviews ?? 0],
    ["Upcoming bookings", s.upcoming_bookings],
    ["Live questions", s.questions],
  ] : [];

  const quickActions = [
    ["/admin/live-interviews", "video", "Schedule Live Interview", "Create a proctored coding room with video, chat & whiteboard"],
    ["/admin/ml-models", "ml", "ML Models & Plagiarism", "Inspect CV metrics, Σ covariance heatmap, skillset & AST clones"],
    ["/admin/calibration", "calibration", "2PL IRT Calibration", "Inspect ICC curves & apply MAP difficulty/discrimination"],
    ["/admin/reports", "reports", "Exam Analytics & CSV", "View grade distributions, course averages, and export CSV"],
  ];

  return (
    <div className="page wide-page">
      <div className="hero-banner">
        <div>
          <span className="tag open" style={{ marginBottom: 6 }}>Command Center</span>
          <h1 style={{ margin: "2px 0 4px" }}>Interview Studio Dashboard</h1>
          <small className="muted">Monitor live coding rooms, ML skillset models, IRT calibration, and cryptographic integrity in real time.</small>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <Link className="button primary" to="/admin/live-interviews">+ Schedule Live Interview</Link>
          <Link className="button" to="/admin/ml-models">Open ML &amp; Skillset →</Link>
        </div>
      </div>

      <Alert>{error}</Alert>

      {!s ? (
        <SkeletonCards count={6} />
      ) : (
        <div className="grid cards">
          {cards.map(([k, v]) => (
            <div key={k} className="card stat">
              <b>{v}</b>
              <span>{k}</span>
            </div>
          ))}
        </div>
      )}

      <h3 style={{ marginTop: 18 }}>Quick Actions</h3>
      <div className="grid two">
        {quickActions.map(([to, icon, title, desc]) => (
          <Link key={to} to={to} className="card quick-action">
            <div className="bento-icon" style={{ margin: 0 }}><Icon name={icon} size={20} /></div>
            <div>
              <strong style={{ display: "block", color: "var(--heading)" }}>{title}</strong>
              <small className="muted">{desc}</small>
            </div>
          </Link>
        ))}
      </div>

      <div className="card">
        <div className="row between">
          <h3 style={{ margin: 0 }}>Recent Interview Sessions</h3>
          <Link to="/admin/sessions">View all sessions →</Link>
        </div>
        <table>
          <thead><tr><th>Candidate</th><th>Course</th><th>Progress</th><th>Status</th><th>Started</th><th /></tr></thead>
          <tbody>
            {(recent.data || []).length === 0 && <tr><td colSpan={6} className="muted">No interview sessions recorded yet.</td></tr>}
            {(recent.data || []).slice(0, 6).map((x) => (
              <tr key={x.id}>
                <td><strong>{x.candidate_name}</strong>{x.is_live_proctored && <span className="tag active" style={{ marginLeft: 6 }}>Live</span>}</td>
                <td>{x.course || "—"}</td>
                <td>{x.answered}/{x.n_max}</td>
                <td><span className={"tag " + x.status}>{x.status}</span></td>
                <td><small className="muted">{fmtDate(x.started_at)}</small></td>
                <td><Link className="button small-btn" to={"/admin/sessions/" + x.id}>{x.status === "active" ? "Watch live →" : "Inspect →"}</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
