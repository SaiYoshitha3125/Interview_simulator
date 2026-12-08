import { useState } from "react";
import { api } from "../api.js";
import { Alert, Field, fmtDate, useLoad } from "../components/ui.jsx";

const blank = { candidate_name: "", candidate_email: "", role_label: "", max_questions: "", course_id: "", weights: {} };

export default function Invites() {
  const subs = useLoad(() => api.admin.get("/subjects"), []);
  const courses = useLoad(() => api.admin.get("/courses"), []);
  const { data, error, reload } = useLoad(() => api.admin.get("/invites"), []);
  const [f, setF] = useState(blank);
  const [msg, setMsg] = useState("");
  const cname = Object.fromEntries((courses.data || []).map((c) => [c.id, c.name]));
  const shown = (subs.data || []).filter((s) => !f.course_id || String(s.course_id) === f.course_id);

  async function create(e) {
    e.preventDefault(); setMsg("");
    const subject_weights = Object.fromEntries(Object.entries(f.weights).filter(([, v]) => v !== "").map(([k, v]) => [k, Number(v)]));
    try {
      await api.admin.post("/invites", { candidate_name: f.candidate_name, candidate_email: f.candidate_email, role_label: f.role_label,
        max_questions: f.max_questions === "" ? null : Number(f.max_questions), course_id: f.course_id === "" ? null : Number(f.course_id), subject_weights });
      setF(blank); reload();
    } catch (x) { setMsg(x.message); }
  }
  const link = (c) => `${window.location.origin}/i/${c}`;

  return (
    <div className="page">
      <h1>Invites</h1>
      <p className="muted">One-time links for individual candidates. Optionally choose the course, question limit and subject weights for the role.</p>
      <form className="card" onSubmit={create}>
        <div className="grid two">
          <Field label="Candidate name"><input value={f.candidate_name} onChange={(e) => setF({ ...f, candidate_name: e.target.value })} /></Field>
          <Field label="Email"><input value={f.candidate_email} onChange={(e) => setF({ ...f, candidate_email: e.target.value })} /></Field>
          <Field label="Course" hint="Blank = the first course">
            <select value={f.course_id} onChange={(e) => setF({ ...f, course_id: e.target.value, weights: {} })}>
              <option value="">Default course</option>{(courses.data || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </Field>
          <Field label="Role label"><input value={f.role_label} placeholder="e.g. Backend engineer" onChange={(e) => setF({ ...f, role_label: e.target.value })} /></Field>
          <Field label="Max questions" hint="Blank = use the default setting"><input type="number" min="1" value={f.max_questions} onChange={(e) => setF({ ...f, max_questions: e.target.value })} /></Field>
        </div>
        <h4>Subject weights for this role (blank = subject default)</h4>
        <div className="grid cards">
          {shown.map((s) => (
            <Field key={s.id} label={`${s.name} (default ${s.weight})`}>
              <input type="number" step="0.1" min="0" value={f.weights[s.id] ?? ""} onChange={(e) => setF({ ...f, weights: { ...f.weights, [s.id]: e.target.value } })} />
            </Field>
          ))}
        </div>
        <Alert>{msg}</Alert>
        <button className="primary">Create invite</button>
      </form>
      <Alert>{error}</Alert>
      <table>
        <thead><tr><th>Code</th><th>Candidate</th><th>Course</th><th>Role</th><th>Limit</th><th>Status</th><th>Created</th><th>Link</th><th /></tr></thead>
        <tbody>
          {(data || []).map((i) => (
            <tr key={i.id}>
              <td><code>{i.code}</code></td><td>{i.candidate_name || "—"}</td><td>{cname[i.course_id] || "default"}</td><td>{i.role_label || "—"}</td><td>{i.max_questions ?? "default"}</td>
              <td><span className={"tag " + (i.used ? "completed" : "open")}>{i.used ? "used" : "open"}</span></td><td>{fmtDate(i.created_at)}</td>
              <td><button onClick={() => navigator.clipboard?.writeText(link(i.code))}>Copy link</button></td>
              <td><button className="ghost" onClick={async () => { await api.admin.del("/invites/" + i.id); reload(); }}>Delete</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
