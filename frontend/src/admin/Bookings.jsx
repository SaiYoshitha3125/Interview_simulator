import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { Alert, fmtDate, useLoad } from "../components/ui.jsx";

export default function Bookings() {
  const nav = useNavigate();
  const [status, setStatus] = useState("");
  const { data, error, reload } = useLoad(() => api.admin.get("/bookings" + (status ? "?status=" + status : "")), [status], 20000);
  const [msg, setMsg] = useState("");
  async function setS(b, s) {
    try { await api.admin.put("/bookings/" + b.id, { status: s }); reload(); } catch (e) { setMsg(e.message); }
  }
  async function launchLive(b) {
    setMsg("");
    try {
      const r = await api.admin.post(`/bookings/${b.id}/launch`);
      nav("/admin/sessions/" + r.session_id);
    } catch (e) { setMsg(e.message); }
  }
  return (
    <div className="page">
      <div className="row between">
        <h1>Mentor bookings</h1>
        <select style={{ width: "auto" }} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option><option value="booked">Booked</option><option value="completed">Completed</option><option value="cancelled">Cancelled</option>
        </select>
      </div>
      <Alert>{error || msg}</Alert>
      <table>
        <thead><tr><th>When</th><th>Student</th><th>Mentor</th><th>Type / course</th><th>Status</th><th>Room</th><th /></tr></thead>
        <tbody>
          {(data || []).length === 0 && <tr><td colSpan={7} className="muted">No bookings.</td></tr>}
          {(data || []).map((b) => (
            <tr key={b.id}>
              <td>{fmtDate(b.start_at)}<br /><small className="muted">{b.duration_min} min</small></td>
              <td>{b.student_name}<br /><small className="muted">{b.student_email}</small></td>
              <td>{b.mentor_name}</td>
              <td>
                <span className={"tag " + (b.session_type === "live_interview" ? "active" : "")} style={{ marginRight: 6 }}>
                  {b.session_type === "live_interview" ? "Live coding interview" : "Mentor chat"}
                </span>
                {b.course || "General"}
                {b.topic ? <><br /><small className="muted">{b.topic}</small></> : null}
              </td>
              <td><span className={"tag " + b.status}>{b.status}</span></td>
              <td className="nowrap">
                {b.status !== "cancelled" && b.session_type === "live_interview" ? (
                  <button className="primary small-btn" onClick={() => launchLive(b)}>
                    {b.interview_session_id ? "Watch room" : "Start live"}
                  </button>
                ) : b.status !== "cancelled" ? (
                  <>
                    <Link className="button primary small-btn" to={`/admin/bookings/${b.id}/room`}>In-app room</Link>{" "}
                    {b.meeting_link && <a href={b.meeting_link} target="_blank" rel="noreferrer" style={{ fontSize: ".85em" }}>External</a>}
                  </>
                ) : "—"}
              </td>
              <td className="nowrap">
                {b.status === "booked" && <button onClick={() => setS(b, "completed")}>Mark completed</button>}{" "}
                {b.status === "booked" && <button className="ghost danger" onClick={() => setS(b, "cancelled")}>Cancel</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
