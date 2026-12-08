import { useState } from "react";
import { api } from "../api.js";
import { Alert, useLoad } from "../components/ui.jsx";

const empty = { name: "", description: "", icon: "📘", is_active: true };

function Row({ c, onSave, onDelete }) {
  const [v, setV] = useState(c);
  const dirty = JSON.stringify({ ...v, subjects: 0, n_questions: 0 }) !== JSON.stringify({ ...c, subjects: 0, n_questions: 0 });
  return (
    <tr>
      <td><input style={{ width: 60 }} value={v.icon} onChange={(e) => setV({ ...v, icon: e.target.value })} /></td>
      <td><input value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} /></td>
      <td><input value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} /></td>
      <td>{c.subjects.length} subjects · {c.n_questions} questions</td>
      <td><input type="checkbox" checked={v.is_active} onChange={(e) => setV({ ...v, is_active: e.target.checked })} /></td>
      <td className="nowrap"><button className="primary" disabled={!dirty} onClick={() => onSave(v)}>Save</button> <button className="ghost" onClick={onDelete}>Delete</button></td>
    </tr>
  );
}

export default function Courses() {
  const { data, error, reload } = useLoad(() => api.admin.get("/courses"), []);
  const [draft, setDraft] = useState(empty);
  const [msg, setMsg] = useState("");
  async function save(c) {
    setMsg("");
    try {
      const body = { name: c.name, description: c.description, icon: c.icon, is_active: c.is_active };
      c.id ? await api.admin.put("/courses/" + c.id, body) : await api.admin.post("/courses", body);
      if (!c.id) setDraft(empty);
      reload();
    } catch (e) { setMsg(e.message); }
  }
  async function del(c) {
    if (!window.confirm(`Delete course "${c.name}"?`)) return;
    try { await api.admin.del("/courses/" + c.id); reload(); } catch (e) { setMsg(e.message); }
  }
  return (
    <div className="page">
      <h1>Courses</h1>
      <p className="muted">A course is a group of subjects a student can pick, for example DSA, Python or SQL. Add a course here, then add subjects to it under <em>Subjects</em> and questions under <em>Questions</em>.</p>
      <Alert>{error || msg}</Alert>
      <table>
        <thead><tr><th>Icon</th><th>Name</th><th>Description</th><th>Content</th><th>Active</th><th /></tr></thead>
        <tbody>
          {(data || []).map((c) => <Row key={c.id} c={c} onSave={save} onDelete={() => del(c)} />)}
          <tr>
            <td><input style={{ width: 60 }} value={draft.icon} onChange={(e) => setDraft({ ...draft, icon: e.target.value })} /></td>
            <td><input value={draft.name} placeholder="New course" onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></td>
            <td><input value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></td>
            <td /><td />
            <td><button className="primary" disabled={!draft.name.trim()} onClick={() => save(draft)}>Add</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
