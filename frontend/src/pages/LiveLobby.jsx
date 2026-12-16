import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import { Alert, fmtDate, parseUtc, useLoad } from "../components/ui.jsx";
import { ThemeToggle } from "../theme.jsx";

export default function LiveLobby() {
  const { code } = useParams();
  const nav = useNavigate();
  const { data: info, error } = useLoad(() => api.liveLobby(code), [code], 10000);
  const [now, setNow] = useState(Date.now());
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(t);
  }, []);

  async function join() {
    setBusy(true);
    setErr("");
    try {
      const r = await api.liveJoin(code);
      localStorage.setItem("st_" + r.session_id, r.access_token);
      nav(r.status === "completed" ? "/report/" + r.session_id : "/interview/" + r.session_id);
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (error) {
    return (
      <div className="auth-sanctuary-page">
        <div className="sanctuary-nav-wrap">
          <header className="sanctuary-nav">
            <BrandLogo badge="Live" />
            <div className="sanctuary-nav-links">
              <Link to="/" className="sanctuary-nav-link">Home</Link>
            </div>
            <div className="sanctuary-nav-actions"><ThemeToggle /></div>
          </header>
        </div>
        <div className="auth-sanctuary-center">
          <div className="sketch-card sketch-card-accent auth-sanctuary-box">
            <h2>Live interview not found</h2>
            <Alert>{error}</Alert>
            <Link className="button" to="/">← Back home</Link>
          </div>
        </div>
      </div>
    );
  }
  if (!info) return <div className="center muted">Loading live interview…</div>;

  const start = parseUtc(info.scheduled_at).getTime();
  const opensAt = start - 10 * 60000;
  const minsLeft = Math.max(0, Math.ceil((opensAt - now) / 60000));
  const ready = info.can_join_now || info.status === "live" || now >= opensAt;

  return (
    <div className="auth-sanctuary-page">
      <div className="sanctuary-nav-wrap">
        <header className="sanctuary-nav">
          <BrandLogo badge="Live" />
          <div className="sanctuary-nav-links">
            <Link to="/" className="sanctuary-nav-link">Home</Link>
            <Link to="/mentor" className="sanctuary-nav-link">Mentor</Link>
            <Link to="/admin" className="sanctuary-nav-link">Admin</Link>
          </div>
          <div className="sanctuary-nav-actions"><ThemeToggle /></div>
        </header>
      </div>
      <div className="auth-sanctuary-center">
        <div className="sketch-card sketch-card-accent auth-sanctuary-box" style={{ width: "min(580px, 100%)" }}>
          <div className="row between">
            <span className="tag active">Scheduled live coding interview</span>
            <span className={"tag " + info.status}>{info.status}</span>
          </div>
          <h2 style={{ marginTop: 10 }}>{info.course || "Technical Interview"}</h2>
          <p className="muted">
            Welcome, <strong>{info.candidate_name}</strong>. Your interviewer <strong>{info.interviewer_name}</strong> will watch you code live, chat with you, and connect over in-app video &amp; audio.
          </p>
          <dl className="kv" style={{ margin: "14px 0" }}>
            <dt>Scheduled for</dt><dd>{fmtDate(info.scheduled_at)} ({info.duration_min} min)</dd>
            <dt>Interviewer</dt><dd>{info.interviewer_name}</dd>
            <dt>Join code</dt><dd><code>{info.join_code}</code></dd>
            {info.notes && <><dt>Notes</dt><dd>{info.notes}</dd></>}
          </dl>
          <Alert>{err}</Alert>
          {info.status === "cancelled" ? (
            <p className="muted">This interview was cancelled.</p>
          ) : info.status === "completed" ? (
            <button className="primary" onClick={join} disabled={busy}>View interview report</button>
          ) : ready ? (
            <button className="primary" onClick={join} disabled={busy}>
              {busy ? "Joining…" : info.session_id ? "Enter live interview →" : "Start & join live interview →"}
            </button>
          ) : (
            <div className="row">
              <button disabled>Opens in {minsLeft >= 120 ? Math.round(minsLeft / 60) + " h" : minsLeft + " min"}</button>
              <small className="muted">Unlocks 10 min before start, or as soon as your interviewer opens the room.</small>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
