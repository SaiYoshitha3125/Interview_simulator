import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { parseUtc } from "../components/ui.jsx";

/** In-app join button for mentor rooms and live coding interviews (unlocks 10 min before start, or immediately once started). */
export default function JoinButton({ b, onError }) {
  const nav = useNavigate();
  const [now, setNow] = useState(Date.now());
  const [busy, setBusy] = useState(false);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 15000); return () => clearInterval(t); }, []);
  const start = parseUtc(b.start_at).getTime(), end = parseUtc(b.end_at).getTime();
  if (b.status !== "booked") return null;
  if (now > end && !b.interview_session_id) return <span className="muted">Ended</span>;

  const isLiveInterview = b.session_type === "live_interview";
  const openNow = Boolean(b.interview_session_id) || now >= start - 10 * 60000;

  async function enterLiveInterview() {
    setBusy(true);
    try {
      const r = await api.student.launchBooking(b.id);
      localStorage.setItem("st_" + r.session_id, r.access_token);
      nav("/interview/" + r.session_id);
    } catch (e) {
      onError?.(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (openNow) {
    if (isLiveInterview) {
      return (
        <button className="primary" disabled={busy} onClick={enterLiveInterview}>
          {busy ? "Joining…" : "Join live interview"}
        </button>
      );
    }
    return <Link className="button primary" to={`/student/room/${b.id}`}>Join in-app room</Link>;
  }

  const mins = Math.ceil((start - 10 * 60000 - now) / 60000);
  return <button disabled title="The room opens 10 minutes before the start">Opens in {mins >= 120 ? Math.round(mins / 60) + " h" : mins + " min"}</button>;
}
