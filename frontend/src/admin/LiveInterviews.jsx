import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { Alert, Field, fmtDate, Modal, useLoad } from "../components/ui.jsx";

function defaultLocalDatetime() {
  const d = new Date(Date.now() + 30 * 60000);
  d.setMinutes(Math.ceil(d.getMinutes() / 5) * 5, 0, 0);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function ScheduleModal({ courses, students, mentors, onClose, onSaved }) {
  const [mode, setMode] = useState(students.length ? "student" : "guest");
  const [f, setF] = useState({
    student_id: students[0]?.id ? String(students[0].id) : "",
    candidate_name: "",
    candidate_email: "",
    course_id: courses[0]?.id ? String(courses[0].id) : "",
    mentor_id: "",
    interviewer_name: "",
    scheduled_local: defaultLocalDatetime(),
    duration_min: 45,
    max_questions: "",
    notes: "",
  });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function save(e) {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      const isoTime = new Date(f.scheduled_local).toISOString();
      const body = {
        student_id: mode === "student" && f.student_id ? Number(f.student_id) : null,
        candidate_name: mode === "guest" ? f.candidate_name : "",
        candidate_email: mode === "guest" ? f.candidate_email : "",
        course_id: Number(f.course_id),
        mentor_id: f.mentor_id ? Number(f.mentor_id) : null,
        interviewer_name: f.interviewer_name,
        scheduled_at: isoTime,
        duration_min: Number(f.duration_min),
        max_questions: f.max_questions ? Number(f.max_questions) : null,
        notes: f.notes,
      };
      await api.admin.post("/live-interviews", body);
      onSaved();
    } catch (x) {
      setErr(x.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Schedule live coding interview" onClose={onClose}>
      <form className="form" onSubmit={save}>
        <div className="tabs">
          <button type="button" className={mode === "student" ? "on" : ""} onClick={() => setMode("student")}>Registered student</button>
          <button type="button" className={mode === "guest" ? "on" : ""} onClick={() => setMode("guest")}>External candidate</button>
        </div>

        {mode === "student" ? (
          <Field label="Student">
            <select value={f.student_id} onChange={(e) => setF({ ...f, student_id: e.target.value })}>
              <option value="">Select a student…</option>
              {students.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.email})</option>)}
            </select>
          </Field>
        ) : (
          <>
            <Field label="Candidate name"><input value={f.candidate_name} onChange={(e) => setF({ ...f, candidate_name: e.target.value })} placeholder="Ada Lovelace" required /></Field>
            <Field label="Candidate email (optional)"><input type="email" value={f.candidate_email} onChange={(e) => setF({ ...f, candidate_email: e.target.value })} placeholder="ada@example.com" /></Field>
          </>
        )}

        <Field label="Course / question bank">
          <select value={f.course_id} onChange={(e) => setF({ ...f, course_id: e.target.value })} required>
            {courses.map((c) => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
          </select>
        </Field>

        <div className="grid two">
          <Field label="Date & time (your local time)">
            <input type="datetime-local" value={f.scheduled_local} onChange={(e) => setF({ ...f, scheduled_local: e.target.value })} required />
          </Field>
          <Field label="Duration (minutes)">
            <input type="number" min="15" max="240" step="5" value={f.duration_min} onChange={(e) => setF({ ...f, duration_min: e.target.value })} />
          </Field>
        </div>

        <div className="grid two">
          <Field label="Assign mentor (optional)">
            <select
              value={f.mentor_id}
              onChange={(e) => {
                const mid = e.target.value;
                const m = mentors.find((x) => String(x.id) === mid);
                setF({ ...f, mentor_id: mid, interviewer_name: m ? m.name : f.interviewer_name });
              }}
            >
              <option value="">None / Admin</option>
              {mentors.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </Field>
          <Field label="Interviewer display name">
            <input value={f.interviewer_name} onChange={(e) => setF({ ...f, interviewer_name: e.target.value })} placeholder="Interviewer" />
          </Field>
        </div>

        <Field label="Max questions (optional)" hint="Leave blank to use the global default.">
          <input type="number" min="1" max="60" value={f.max_questions} onChange={(e) => setF({ ...f, max_questions: e.target.value })} placeholder="Default" />
        </Field>

        <Field label="Notes / agenda (optional)">
          <textarea rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} placeholder="Focus on problem-solving communication and edge cases." />
        </Field>

        <Alert>{err}</Alert>
        <div className="row end">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="primary" disabled={busy}>{busy ? "Scheduling…" : "Schedule interview"}</button>
        </div>
      </form>
    </Modal>
  );
}

export default function LiveInterviews() {
  const nav = useNavigate();
  const [status, setStatus] = useState("");
  const { data: list, error, reload } = useLoad(() => api.admin.get("/live-interviews" + (status ? "?status=" + status : "")), [status], 15000);
  const bookings = useLoad(() => api.admin.get("/bookings"), [], 20000);
  const courses = useLoad(() => api.admin.get("/courses"), []);
  const students = useLoad(() => api.admin.get("/students"), []);
  const mentors = useLoad(() => api.admin.get("/mentors"), []);
  const [showNew, setShowNew] = useState(false);
  const [msg, setMsg] = useState({ kind: "error", text: "" });
  const [busyId, setBusyId] = useState(null);

  const liveBookings = (bookings.data || []).filter((b) => b.session_type === "live_interview");

  async function launchScheduled(si) {
    setBusyId("si-" + si.id);
    setMsg({ kind: "error", text: "" });
    try {
      const r = await api.admin.post(`/live-interviews/${si.id}/launch`);
      nav("/admin/sessions/" + r.session_id);
    } catch (e) {
      setMsg({ kind: "error", text: e.message });
    } finally {
      setBusyId(null);
    }
  }

  async function launchBooking(b) {
    setBusyId("bk-" + b.id);
    setMsg({ kind: "error", text: "" });
    try {
      const r = await api.admin.post(`/bookings/${b.id}/launch`);
      nav("/admin/sessions/" + r.session_id);
    } catch (e) {
      setMsg({ kind: "error", text: e.message });
    } finally {
      setBusyId(null);
    }
  }

  async function updateStatus(si, nextStatus) {
    try {
      await api.admin.put(`/live-interviews/${si.id}`, { status: nextStatus });
      reload();
    } catch (e) {
      setMsg({ kind: "error", text: e.message });
    }
  }

  function copyLink(code) {
    const url = `${window.location.origin}/live/${code}`;
    navigator.clipboard?.writeText(url);
    setMsg({ kind: "ok", text: `Copied candidate join link: ${url}` });
  }

  return (
    <div className="page">
      <div className="row between">
        <h1>Live coding interviews</h1>
        <div className="row">
          <select style={{ width: "auto" }} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            <option value="scheduled">Scheduled</option>
            <option value="live">Live</option>
            <option value="completed">Completed</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <button className="primary" onClick={() => setShowNew(true)}>+ Schedule live interview</button>
        </div>
      </div>
      <p className="muted">
        Schedule live coding interviews where an interviewer watches the candidate type in real time, runs in-app video &amp; audio, and chats directly inside the exam room.
      </p>
      <Alert kind={msg.kind}>{error || msg.text}</Alert>

      <h3>Admin-scheduled interviews</h3>
      <table>
        <thead>
          <tr><th>When</th><th>Candidate</th><th>Course</th><th>Interviewer</th><th>Status</th><th>Join link</th><th /></tr>
        </thead>
        <tbody>
          {(list || []).length === 0 && <tr><td colSpan={7} className="muted">No scheduled live interviews yet. Click "+ Schedule live interview" above.</td></tr>}
          {(list || []).map((si) => (
            <tr key={si.id}>
              <td>{fmtDate(si.scheduled_at)}<br /><small className="muted">{si.duration_min} min</small></td>
              <td><strong>{si.candidate_name}</strong>{si.candidate_email ? <><br /><small className="muted">{si.candidate_email}</small></> : null}</td>
              <td>{si.course}{si.notes ? <><br /><small className="muted">{si.notes}</small></> : null}</td>
              <td>{si.interviewer_name}</td>
              <td><span className={"tag " + (si.status === "live" ? "active" : si.status === "scheduled" ? "booked" : si.status)}>{si.status}</span></td>
              <td className="nowrap">
                <code>{si.join_code}</code>{" "}
                <button className="ghost small-btn" onClick={() => copyLink(si.join_code)}>Copy link</button>
              </td>
              <td className="nowrap">
                {si.status !== "cancelled" && (
                  <button
                    className="primary small-btn"
                    disabled={busyId === "si-" + si.id}
                    onClick={() => launchScheduled(si)}
                  >
                    {si.status === "completed" ? "View session" : si.session_id ? "Join watch room" : "Start & watch live"}
                  </button>
                )}{" "}
                {(si.status === "scheduled" || si.status === "live") && (
                  <button className="ghost danger small-btn" onClick={() => updateStatus(si, "cancelled")}>Cancel</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 style={{ marginTop: 24 }}>Student-booked live coding interviews</h3>
      <table>
        <thead>
          <tr><th>When</th><th>Student</th><th>Mentor</th><th>Course / topic</th><th>Status</th><th /></tr>
        </thead>
        <tbody>
          {liveBookings.length === 0 && <tr><td colSpan={6} className="muted">No student-booked live coding interviews yet. Students can book one from "Book a mentor".</td></tr>}
          {liveBookings.map((b) => (
            <tr key={b.id}>
              <td>{fmtDate(b.start_at)}<br /><small className="muted">{b.duration_min} min</small></td>
              <td>{b.student_name}<br /><small className="muted">{b.student_email}</small></td>
              <td>{b.mentor_name}</td>
              <td>{b.course || "Default course"}{b.topic ? <><br /><small className="muted">{b.topic}</small></> : null}</td>
              <td><span className={"tag " + b.status}>{b.status}</span></td>
              <td className="nowrap">
                {b.status !== "cancelled" && (
                  <button
                    className="primary small-btn"
                    disabled={busyId === "bk-" + b.id}
                    onClick={() => launchBooking(b)}
                  >
                    {b.interview_session_id ? "Open watch room" : "Start & watch live"}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {showNew && (
        <ScheduleModal
          courses={(courses.data || []).filter((c) => c.is_active)}
          students={students.data || []}
          mentors={(mentors.data || []).filter((m) => m.is_active)}
          onClose={() => setShowNew(false)}
          onSaved={() => { setShowNew(false); reload(); }}
        />
      )}
    </div>
  );
}
