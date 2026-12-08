import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { Alert, fmtDate, parseUtc, useLoad } from "../components/ui.jsx";
import JoinButton from "./JoinButton.jsx";

export default function Meetings() {
  const nav = useNavigate();
  const { data, error, reload } = useLoad(() => api.student.bookings(), [], 30000);
  const scheduled = useLoad(() => api.student.liveInterviews(), [], 20000);
  const [msg, setMsg] = useState("");
  const [busyId, setBusyId] = useState(null);

  async function cancel(b) {
    if (!window.confirm("Cancel this session?")) return;
    try { await api.student.cancel(b.id); reload(); } catch (e) { setMsg(e.message); }
  }

  async function joinScheduled(si) {
    setBusyId(si.id);
    setMsg("");
    try {
      const r = await api.student.joinLiveInterview(si.id);
      localStorage.setItem("st_" + r.session_id, r.access_token);
      nav(r.status === "completed" ? "/report/" + r.session_id : "/interview/" + r.session_id);
    } catch (e) {
      setMsg(e.message);
    } finally {
      setBusyId(null);
    }
  }

  const scheduledRows = scheduled.data || [];

  return (
    <>
      <h1>My meetings &amp; live interviews</h1>
      <Alert>{error || scheduled.error || msg}</Alert>

      {scheduledRows.length > 0 && (
        <>
          <h3>Scheduled live coding interviews</h3>
          <table>
            <thead><tr><th>When</th><th>Interviewer</th><th>Course / notes</th><th>Status</th><th /></tr></thead>
            <tbody>
              {scheduledRows.map((si) => {
                const start = parseUtc(si.scheduled_at).getTime();
                const mins = Math.ceil((start - 10 * 60000 - Date.now()) / 60000);
                const ready = si.can_join_now || si.status === "live" || mins <= 0;
                return (
                  <tr key={si.id}>
                    <td>{fmtDate(si.scheduled_at)}<br /><small className="muted">{si.duration_min} min</small></td>
                    <td>{si.interviewer_name}</td>
                    <td><strong>{si.course}</strong>{si.notes ? <><br /><small className="muted">{si.notes}</small></> : null}</td>
                    <td><span className={"tag " + (si.status === "live" ? "active" : si.status === "scheduled" ? "booked" : si.status)}>{si.status}</span></td>
                    <td className="nowrap">
                      {si.status === "cancelled" ? null : si.status === "completed" && si.session_id ? (
                        <button onClick={() => joinScheduled(si)} disabled={busyId === si.id}>View report</button>
                      ) : ready ? (
                        <button className="primary" onClick={() => joinScheduled(si)} disabled={busyId === si.id}>
                          {busyId === si.id ? "Joining…" : "Join live interview"}
                        </button>
                      ) : (
                        <button disabled title="Unlocks 10 minutes before start, or when interviewer opens the room">
                          Opens in {mins >= 120 ? Math.round(mins / 60) + " h" : mins + " min"}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </>
      )}

      <h3>Booked mentor sessions</h3>
      {(data || []).length === 0 && <p className="muted">No booked sessions yet. Book a mentor chat or live coding interview from the menu above.</p>}
      {(data || []).length > 0 && (
        <table>
          <thead><tr><th>When</th><th>Mentor</th><th>Type / course</th><th>Status</th><th /></tr></thead>
          <tbody>
            {(data || []).map((b) => {
              const upcoming = b.status === "booked" && new Date(b.start_at) > new Date();
              return (
                <tr key={b.id}>
                  <td>{fmtDate(b.start_at)}<br /><small className="muted">{b.duration_min} min</small></td>
                  <td>{b.mentor_name}</td>
                  <td>
                    <span className={"tag " + (b.session_type === "live_interview" ? "active" : "")} style={{ marginRight: 6 }}>
                      {b.session_type === "live_interview" ? "Live coding interview" : "Mentor chat"}
                    </span>
                    {b.course || "General"}{b.topic ? <><br /><small className="muted">{b.topic}</small></> : null}
                  </td>
                  <td><span className={"tag " + b.status}>{b.status}</span></td>
                  <td className="nowrap">
                    <JoinButton b={b} onError={setMsg} />{" "}
                    {b.status === "booked" && b.session_type !== "live_interview" && b.meeting_link && !b.meeting_link.startsWith("https://meet.jit.si/") && (
                      <a className="button ghost" href={b.meeting_link} target="_blank" rel="noreferrer">External link</a>
                    )}
                    {upcoming && <button className="ghost danger" onClick={() => cancel(b)}>Cancel</button>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </>
  );
}
