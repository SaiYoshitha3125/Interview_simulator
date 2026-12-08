import { useState } from "react";
import { api } from "../api.js";
import { Alert, Field, fmtDate, Modal, useLoad } from "../components/ui.jsx";

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const blank = { name: "", email: "", password: "", bio: "", course_ids: [], meeting_url: "", is_active: true };

function MentorForm({ initial, courses, onClose, onSaved }) {
  const [f, setF] = useState({ password: "", ...initial });
  const [err, setErr] = useState("");
  const toggle = (id) => setF({ ...f, course_ids: f.course_ids.includes(id) ? f.course_ids.filter((x) => x !== id) : [...f.course_ids, id] });
  async function save() {
    try {
      const body = { name: f.name, email: f.email, password: f.password || "", bio: f.bio, course_ids: f.course_ids, meeting_url: f.meeting_url, is_active: f.is_active };
      f.id ? await api.admin.put("/mentors/" + f.id, body) : await api.admin.post("/mentors", body);
      onSaved();
    } catch (e) { setErr(e.message); }
  }
  return (
    <Modal title={f.id ? "Edit mentor" : "New mentor"} onClose={onClose}>
      <Field label="Name"><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <Field label="Email (Mentor Portal login)"><input value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
      <Field label="Mentor Portal Password" hint={f.id ? "Leave blank to keep existing password" : "Leave blank for default: mentor123"}>
        <input type="password" value={f.password || ""} onChange={(e) => setF({ ...f, password: e.target.value })} />
      </Field>
      <Field label="About"><textarea rows={3} value={f.bio} onChange={(e) => setF({ ...f, bio: e.target.value })} /></Field>
      <Field label="Courses this mentor covers" hint="Students filter mentors by course. Leave all unticked to show the mentor for every course.">
        <div>{courses.map((c) => <label key={c.id} style={{ display: "block" }}><input type="checkbox" checked={f.course_ids.includes(c.id)} onChange={() => toggle(c.id)} /> {c.icon} {c.name}</label>)}</div>
      </Field>
      <Field label="Meeting link (optional)" hint="Paste a fixed Zoom / Google Meet / Teams room. Leave blank and every booking gets its own private Jitsi Meet room, which needs no account.">
        <input value={f.meeting_url} placeholder="https://meet.google.com/xxx-xxxx-xxx" onChange={(e) => setF({ ...f, meeting_url: e.target.value })} />
      </Field>
      <label><input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} /> Active (visible to students)</label>
      <Alert>{err}</Alert>
      <div className="row end"><button onClick={onClose}>Cancel</button><button className="primary" disabled={!f.name.trim()} onClick={save}>Save</button></div>
    </Modal>
  );
}

function Slots({ mentor, onClose, onChanged }) {
  const today = new Date().toISOString().slice(0, 10);
  const [g, setG] = useState({ from: today, to: today, start: "10:00", end: "12:00", len: 30, days: [1, 2, 3, 4, 5] });
  const [msg, setMsg] = useState({ kind: "ok", text: "" });
  const slots = useLoad(() => api.admin.get(`/mentors/${mentor.id}/slots`), [mentor.id]);

  function buildStarts() {
    const out = [];
    const [fy, fm, fd] = g.from.split("-").map(Number), [ty, tm, td] = g.to.split("-").map(Number);
    const [sh, sm] = g.start.split(":").map(Number), [eh, em] = g.end.split(":").map(Number);
    for (let d = new Date(fy, fm - 1, fd); d <= new Date(ty, tm - 1, td); d.setDate(d.getDate() + 1)) {
      if (!g.days.includes(d.getDay())) continue;
      const end = new Date(d.getFullYear(), d.getMonth(), d.getDate(), eh, em).getTime();
      for (let t = new Date(d.getFullYear(), d.getMonth(), d.getDate(), sh, sm); t.getTime() + g.len * 60000 <= end; t = new Date(t.getTime() + g.len * 60000)) out.push(t.toISOString());
    }
    return out;
  }
  async function generate() {
    const starts = buildStarts();
    if (!starts.length) return setMsg({ kind: "error", text: "That range produces no slots. Check the dates, weekdays and times." });
    if (starts.length > 400) return setMsg({ kind: "error", text: "Too many slots at once (max 400). Use a shorter date range." });
    try {
      const r = await api.admin.post(`/mentors/${mentor.id}/slots/batch`, { starts, duration_min: Number(g.len) });
      setMsg({ kind: "ok", text: `Created ${r.created} slots (${r.skipped} skipped: past or already existing).` });
      slots.reload(); onChanged();
    } catch (e) { setMsg({ kind: "error", text: e.message }); }
  }
  async function del(s) {
    try { await api.admin.del("/slots/" + s.id); slots.reload(); onChanged(); } catch (e) { setMsg({ kind: "error", text: e.message }); }
  }
  const dayToggle = (d) => setG({ ...g, days: g.days.includes(d) ? g.days.filter((x) => x !== d) : [...g.days, d] });

  return (
    <Modal title={`Availability: ${mentor.name}`} onClose={onClose} wide>
      <p className="muted">Times you enter are in your local time zone. Students see them in theirs.</p>
      <div className="grid cards">
        <Field label="From date"><input type="date" value={g.from} onChange={(e) => setG({ ...g, from: e.target.value })} /></Field>
        <Field label="To date"><input type="date" value={g.to} onChange={(e) => setG({ ...g, to: e.target.value })} /></Field>
        <Field label="Daily start"><input type="time" value={g.start} onChange={(e) => setG({ ...g, start: e.target.value })} /></Field>
        <Field label="Daily end"><input type="time" value={g.end} onChange={(e) => setG({ ...g, end: e.target.value })} /></Field>
        <Field label="Slot length (min)"><input type="number" min="10" max="240" step="5" value={g.len} onChange={(e) => setG({ ...g, len: Number(e.target.value) })} /></Field>
      </div>
      <div className="row">{DAYS.map((d, i) => <label key={d}><input type="checkbox" checked={g.days.includes(i)} onChange={() => dayToggle(i)} /> {d}</label>)}
        <button className="primary" onClick={generate}>Create slots</button></div>
      <Alert kind={msg.kind}>{msg.text}</Alert>
      <h4>Upcoming slots</h4>
      <table className="tight">
        <thead><tr><th>When</th><th>Length</th><th>Status</th><th /></tr></thead>
        <tbody>
          {(slots.data || []).length === 0 && <tr><td colSpan={4} className="muted">No slots yet.</td></tr>}
          {(slots.data || []).map((s) => (
            <tr key={s.id}><td>{fmtDate(s.start_at)}</td><td>{s.duration_min} min</td>
              <td>{s.booked ? <span className="tag booked">booked by {s.student || "student"}</span> : <span className="tag open">free</span>}</td>
              <td>{!s.booked && <button className="ghost" onClick={() => del(s)}>Remove</button>}</td></tr>
          ))}
        </tbody>
      </table>
    </Modal>
  );
}

export default function Mentors() {
  const { data, error, reload } = useLoad(() => api.admin.get("/mentors"), []);
  const courses = useLoad(() => api.admin.get("/courses"), []);
  const [edit, setEdit] = useState(null);
  const [slots, setSlots] = useState(null);
  const [msg, setMsg] = useState("");
  async function del(m) {
    if (!window.confirm(`Delete mentor "${m.name}"? A mentor with booking history is deactivated instead.`)) return;
    try { await api.admin.del("/mentors/" + m.id); reload(); } catch (e) { setMsg(e.message); }
  }
  return (
    <div className="page">
      <div className="row between"><h1>Mentors</h1><button className="primary" onClick={() => setEdit(blank)}>+ New mentor</button></div>
      <p className="muted">Add mentors, publish their availability, and students can book live meetings. The two sample mentors are placeholders: edit or remove them.</p>
      <Alert>{error || msg}</Alert>
      <table>
        <thead><tr><th>Name</th><th>Courses</th><th>Upcoming slots</th><th>Booked</th><th>Meeting link</th><th>Active</th><th /></tr></thead>
        <tbody>
          {(data || []).map((m) => (
            <tr key={m.id} className={m.is_active ? "" : "dim"}>
              <td><strong>{m.name}</strong><br /><small className="muted">{m.email}</small></td>
              <td>{m.courses.join(", ") || "all"}</td><td>{m.upcoming_slots}</td><td>{m.upcoming_booked}</td>
              <td>{m.meeting_url ? "fixed room" : "auto (Jitsi)"}</td><td>{m.is_active ? "yes" : "no"}</td>
              <td className="nowrap"><button onClick={() => setSlots(m)}>Availability</button> <button onClick={() => setEdit(m)}>Edit</button> <button className="ghost" onClick={() => del(m)}>Delete</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {edit && <MentorForm initial={edit} courses={courses.data || []} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); }} />}
      {slots && <Slots mentor={slots} onClose={() => setSlots(null)} onChanged={reload} />}
    </div>
  );
}
