import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Alert, fmtDate, useLoad } from "../components/ui.jsx";

export default function Sessions() {
  const { data, error } = useLoad(() => api.admin.get("/sessions"), [], 8000);
  return (
    <div className="page">
      <h1>Sessions</h1>
      <p className="muted">Open an active session to watch the candidate type live, join in-app video &amp; audio, chat, and track skill estimates in real time.</p>
      <Alert>{error}</Alert>
      <table>
        <thead><tr><th>Candidate</th><th>Course</th><th>Mode</th><th>Status</th><th>Progress</th><th>Invite</th><th>Started</th><th /></tr></thead>
        <tbody>
          {(data || []).map((s) => (
            <tr key={s.id}>
              <td><strong>{s.candidate_name}</strong>{s.candidate_email ? <><br /><small className="muted">{s.candidate_email}</small></> : null}</td>
              <td>{s.course || "—"}</td>
              <td>{s.is_live_proctored ? <span className="tag open">Live interview</span> : <span className="muted">Self-paced</span>}</td>
              <td><span className={"tag " + s.status}>{s.status}</span></td><td>{s.answered}/{s.n_max}</td>
              <td>{s.invite_code || "open"}</td><td>{fmtDate(s.started_at)}</td>
              <td><Link to={"/admin/sessions/" + s.id}>{s.status === "active" ? "Watch live" : "View"}</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
