import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Alert, fmtDate, useLoad } from "../components/ui.jsx";

export default function Results() {
  const { data, error } = useLoad(() => api.student.results(), []);
  return (
    <>
      <h1>My results</h1>
      <p className="muted">Score counts the credit you earned on each question, with harder questions weighing more. Ability is the adaptive model's more cautious estimate of your level. Marks add up your partial credit.</p>
      <Alert>{error}</Alert>
      {(data || []).length === 0 && <p className="muted">No completed exams yet.</p>}
      <table>
        <thead><tr><th>Course</th><th>Date</th><th>Score</th><th>Ability</th><th>Grade</th><th>Marks</th><th>Questions</th><th /></tr></thead>
        <tbody>
          {(data || []).map((r) => (
            <tr key={r.id}>
              <td>{r.course_name || "—"}</td><td>{fmtDate(r.completed_at)}</td><td><strong>{r.score}%</strong></td><td>{r.ability_score}%</td>
              <td><span className={"tag " + r.grade}>{r.grade}</span></td><td>{r.marks_obtained} / {r.marks_total}</td><td>{r.questions_answered}</td>
              <td><Link to={"/report/" + r.session_id}>View report</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
