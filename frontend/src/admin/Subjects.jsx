import { useState } from "react";
import { api } from "../api.js";
import { Alert, useLoad } from "../components/ui.jsx";

const empty = { name: "", description: "", weight: 1, is_active: true, course_id: "" };

function CourseSelect({ value, courses, onChange }) {
  return (
    <select value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
      <option value="">(no course)</option>
      {courses.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
    </select>
  );
}

function Row({ s, courses, onSave, onDelete }) {
  const [v, setV] = useState({ ...s, course_id: s.course_id ?? "" });
  const dirty = JSON.stringify(v) !== JSON.stringify({ ...s, course_id: s.course_id ?? "" });
  return (
    <tr>
      <td><input value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} /></td>
      <td><CourseSelect value={v.course_id} courses={courses} onChange={(x) => setV({ ...v, course_id: x })} /></td>
      <td><input value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} /></td>
      <td><input type="number" step="0.1" min="0" value={v.weight} onChange={(e) => setV({ ...v, weight: e.target.value })} /></td>
      <td>{s.question_count}</td>
      <td><input type="checkbox" checked={v.is_active} onChange={(e) => setV({ ...v, is_active: e.target.checked })} /></td>
      <td className="nowrap"><button className="primary" disabled={!dirty} onClick={() => onSave(v)}>Save</button> <button className="ghost" onClick={onDelete}>Delete</button></td>
    </tr>
  );
}

export default function Subjects() {
  const { data, error, reload } = useLoad(() => api.admin.get("/subjects"), []);
  const courses = useLoad(() => api.admin.get("/courses"), []);
  const [draft, setDraft] = useState(empty);
  const [msg, setMsg] = useState("");
  const cs = courses.data || [];

  async function save(s) {
    setMsg("");
    try {
      const body = { name: s.name, description: s.description, weight: Number(s.weight), is_active: s.is_active, course_id: s.course_id === "" ? null : Number(s.course_id) };
      s.id ? await api.admin.put("/subjects/" + s.id, body) : await api.admin.post("/subjects", body);
      if (!s.id) setDraft(empty);
      reload(); courses.reload();
    } catch (e) { setMsg(e.message); }
  }
  async function del(s) {
    if (!window.confirm(`Delete subject "${s.name}"?`)) return;
    try { await api.admin.del("/subjects/" + s.id); reload(); } catch (e) { setMsg(e.message); }
  }
  return (
    <div className="page">
      <h1>Subjects</h1>
      <p className="muted">Subjects are the skills measured inside a course. The weight tells the selector how much a subject matters: 0 skips it, 2 gives it twice the priority.</p>
      <Alert>{error || msg}</Alert>
      <table>
        <thead><tr><th>Name</th><th>Course</th><th>Description</th><th>Weight</th><th>Questions</th><th>Active</th><th /></tr></thead>
        <tbody>
          {(data || []).map((s) => <Row key={s.id} s={s} courses={cs} onSave={save} onDelete={() => del(s)} />)}
          <tr>
            <td><input value={draft.name} placeholder="New subject" onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></td>
            <td><CourseSelect value={draft.course_id} courses={cs} onChange={(x) => setDraft({ ...draft, course_id: x })} /></td>
            <td><input value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></td>
            <td><input type="number" step="0.1" min="0" value={draft.weight} onChange={(e) => setDraft({ ...draft, weight: e.target.value })} /></td>
            <td /><td />
            <td><button className="primary" onClick={() => save(draft)} disabled={!draft.name.trim()}>Add</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
