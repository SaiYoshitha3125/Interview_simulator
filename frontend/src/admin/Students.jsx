import { api } from "../api.js";
import { Alert, fmtDate, useLoad } from "../components/ui.jsx";

export default function Students() {
  const { data, error } = useLoad(() => api.admin.get("/students"), []);
  return (
    <div className="page">
      <h1>Students</h1>
      <p className="muted">Everyone with an account. Exam records of guests (no account) appear in Reports only.</p>
      <Alert>{error}</Alert>
      <table>
        <thead><tr><th>Name</th><th>Email</th><th>Joined</th><th>Exams</th><th>Best score</th><th>Last score</th><th>Last exam</th><th>Mentor sessions</th></tr></thead>
        <tbody>
          {(data || []).length === 0 && <tr><td colSpan={8} className="muted">No students have registered yet.</td></tr>}
          {(data || []).map((s) => (
            <tr key={s.id}><td>{s.name}</td><td>{s.email}</td><td>{fmtDate(s.joined)}</td><td>{s.exams}</td>
              <td>{s.best_score ?? "—"}</td><td>{s.last_score ?? "—"}</td><td>{fmtDate(s.last_exam)}</td><td>{s.bookings}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
