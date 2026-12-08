import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import { Icon } from "../components/Icons.jsx";
import { Alert, Field } from "../components/ui.jsx";
import { ThemeToggle } from "../theme.jsx";

const logistic = (x) => 1 / (1 + Math.exp(-x));

/** Live 2PL-IRT + Kalman mini-playground right on the Landing Hero */
function AdaptivePlayground() {
  const [mu, setMu] = useState(0.0);
  const [varS, setVarS] = useState(1.0);
  const [step, setStep] = useState(0);
  const [lastMsg, setLastMsg] = useState("Click Pass, Partial, or Fail to watch the adaptive engine respond live.");

  const sigma = Math.sqrt(varS);
  const pct = Math.round(logistic(mu) * 100);
  const lo = Math.round(logistic(mu - 1.96 * sigma) * 100);
  const hi = Math.round(logistic(mu + 1.96 * sigma) * 100);
  const tierIdx = mu < -0.9 ? 0 : mu < -0.15 ? 1 : mu < 0.65 ? 2 : mu < 1.35 ? 3 : 4;
  const tierName = ["Warm-up", "Core", "Intermediate", "Hard", "Expert"][tierIdx];

  function simulate(r, label) {
    const a = 1.25;
    const b = mu; // optimal Fisher info picks b ≈ mu
    const P = logistic(a * (mu - b));
    const H = a * P * (1 - P);
    const R = 0.09;
    const K = (varS * H) / (H * H * varS + R);
    const nextMu = Math.max(-2.6, Math.min(2.6, mu + K * (r - P)));
    const nextVar = Math.max(0.06, (1 - K * H) * varS);
    const nextTier = nextMu < -0.9 ? "Warm-up" : nextMu < -0.15 ? "Core" : nextMu < 0.65 ? "Intermediate" : nextMu < 1.35 ? "Hard" : "Expert";
    setMu(nextMu);
    setVarS(nextVar);
    setStep((s) => s + 1);
    setLastMsg(`Recorded ${label} → μ shifted to ${nextMu >= 0 ? "+" : ""}${nextMu.toFixed(2)}, uncertainty σ narrowed to ±${Math.sqrt(nextVar).toFixed(2)}. Next item: ${nextTier}.`);
  }

  return (
    <div className="card playground-card">
      <div className="row between" style={{ marginBottom: 8 }}>
        <span className="row" style={{ gap: 6 }}>
          <Icon name="sparkles" size={16} />
          <strong style={{ fontSize: ".92em" }}>Try the Live Adaptive Engine</strong>
        </span>
        <div className="diff-meter" title="Next selected question difficulty">
          <span>Next: {tierName}</span>
          <span className="diff-bars">
            {[0, 1, 2, 3, 4].map((i) => <i key={i} className={i <= tierIdx ? "on" : ""} />)}
          </span>
        </div>
      </div>

      <div className="row between" style={{ fontSize: ".85em", marginBottom: 4 }}>
        <span>Estimated Ability: <strong>{pct}%</strong> <small className="muted">(95% CI: {lo}%–{hi}%)</small></span>
        <small className="mono muted">σ = {sigma.toFixed(2)} · Q#{step}</small>
      </div>
      <div className="track" style={{ height: 12 }}>
        <div className="ci" style={{ left: `${lo}%`, width: `${Math.max(4, hi - lo)}%` }} />
        <div className="marker" style={{ left: `${pct}%`, height: 18 }} />
      </div>

      <div className="row between" style={{ marginTop: 12 }}>
        <div className="row" style={{ gap: 6 }}>
          <button type="button" className="small-btn primary" onClick={() => simulate(1.0, "Pass (100%)")}>✓ Pass</button>
          <button type="button" className="small-btn" onClick={() => simulate(0.55, "Partial (55%)")}>◐ Partial</button>
          <button type="button" className="small-btn" onClick={() => simulate(0.1, "Fail (10%)")}>✗ Fail</button>
        </div>
        {step > 0 && (
          <button type="button" className="ghost small-btn" onClick={() => { setMu(0); setVarS(1); setStep(0); setLastMsg("Reset to neutral prior (μ = 0.0, σ = 1.0)."); }}>
            Reset
          </button>
        )}
      </div>
      <small className="muted" style={{ display: "block", marginTop: 8 }}>{lastMsg}</small>
    </div>
  );
}

export default function Landing() {
  const { code: urlCode } = useParams();
  const nav = useNavigate();
  const [cfg, setCfg] = useState({ title: "Adaptive Technical Interview", allow_open_sessions: true });
  const [courses, setCourses] = useState([]);
  const [tab, setTab] = useState(urlCode ? "guest" : "signin");
  const [f, setF] = useState({ name: "", email: "", password: "", invite_code: urlCode || "", course_id: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const signedIn = localStorage.getItem("student_token");

  useEffect(() => {
    api.config().then(setCfg).catch(() => {});
    api.courses().then((c) => { setCourses(c); if (c.length) setF((x) => ({ ...x, course_id: x.course_id || String(c[0].id) })); }).catch(() => {});
  }, []);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      if (tab === "guest") {
        const r = await api.start({ name: f.name, email: f.email, invite_code: f.invite_code.trim() || null, course_id: f.course_id ? Number(f.course_id) : null });
        localStorage.setItem("st_" + r.session_id, r.access_token);
        nav("/interview/" + r.session_id);
      } else {
        const r = tab === "register" ? await api.student.register({ name: f.name, email: f.email, password: f.password })
                                      : await api.student.login({ email: f.email, password: f.password });
        localStorage.setItem("student_token", r.token);
        localStorage.setItem("student_name", r.student.name);
        nav("/student");
      }
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  }

  const pillars = [
    ["ml", "AI Skillset & What-If Analyzer", "Classifies Big-O complexity, code quality, voice clarity, developer archetype, and multi-role readiness with Explainable AI."],
    ["video", "Live Video, Whiteboard & Peer Mock", "In-app WebRTC video/audio, real-time keystroke streaming, collaborative system design canvas, and interviewer Co-Pilot."],
    ["courses", "Resume Reality Check & ZPD Plan", "Upload a resume to auto-weight topics, compare claimed vs. verified skills, and match with the best mentor via TF-IDF."],
    ["shield", "Ed25519 QR Certificate & Replay DVR", "Tamper-evident cryptographic audit ledger, AST plagiarism scanner, session replay DVR, and scannable PDF credentials."],
  ];

  return (
    <div className="landing-shell">
      <header className="landing-nav">
        <Link to="/" className="brand-logo">
          <span className="brand-mark-box">IS</span>
          <span>Interview Studio</span>
        </Link>
        <div className="portal-pills">
          <Link to="/" className="portal-pill active">Student Portal</Link>
          <Link to="/mentor" className="portal-pill">Mentor Portal</Link>
          <Link to="/admin" className="portal-pill">Admin Console</Link>
          <ThemeToggle />
        </div>
      </header>

      <div className="landing">
        <div className="hero">
          <span className="hero-badge"><Icon name="sparkles" size={14} /> 2PL-IRT Adaptive Engine · 7-Dimension AI Skillset</span>
          <h1>{cfg.title}</h1>
          <p className="hero-sub">
            An intelligent coding interview studio that adapts every question to your real-time ability, analyzes your engineering skillset from your code &amp; voice, and issues a cryptographically verified PDF certificate.
          </p>
          <div className="ml-chips" style={{ marginBottom: 14 }}>
            {courses.map((c) => <span key={c.id} className="tag open">{c.icon} {c.name}</span>)}
          </div>
          {signedIn && (
            <p style={{ marginBottom: 14 }}>
              <Link className="button primary" to="/student">Continue to my dashboard →</Link>
            </p>
          )}
          <AdaptivePlayground />
        </div>

        <form className="card form auth-card" onSubmit={submit}>
          <h3 style={{ marginTop: 0 }}>Start your session</h3>
          <div className="tabs">
            {[["signin", "Sign in"], ["register", "Create account"], ["guest", "Guest / invite"]].map(([k, l]) => (
              <button type="button" key={k} className={tab === k ? "on" : ""} onClick={() => { setTab(k); setErr(""); }}>{l}</button>
            ))}
          </div>
          {tab !== "signin" && <Field label="Full name"><input value={f.name} onChange={set("name")} placeholder="Your name" /></Field>}
          <Field label="Email"><input type="email" value={f.email} onChange={set("email")} placeholder="you@example.com" /></Field>
          {tab !== "guest" && <Field label="Password" hint={tab === "register" ? "At least 8 characters" : ""}><input type="password" value={f.password} onChange={set("password")} /></Field>}
          {tab === "guest" && (
            <>
              <Field label={"Invite code" + (cfg.allow_open_sessions ? " (optional)" : "")}><input value={f.invite_code} onChange={set("invite_code")} placeholder="e.g. 3F9A12BC" /></Field>
              {!f.invite_code.trim() && (
                <Field label="Course">
                  <select value={f.course_id} onChange={set("course_id")}>{courses.map((c) => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}</select>
                </Field>
              )}
            </>
          )}
          <Alert>{err}</Alert>
          <button className="primary" style={{ marginTop: 6 }} disabled={busy}>
            {busy ? "Please wait…" : tab === "signin" ? "Sign in →" : tab === "register" ? "Create my account →" : "Begin adaptive interview →"}
          </button>
          {tab === "guest" && <small className="muted" style={{ marginTop: 6 }}>Guests can take an exam immediately. Create a free student account to save resumes, earn badges, join peer mocks, and book mentors.</small>}
          <div className="row between" style={{ marginTop: 12, paddingTop: 10, borderTop: "1px solid var(--line)" }}>
            <small className="muted">Role portals:</small>
            <span className="row" style={{ gap: 10 }}>
              <Link to="/mentor"><small>Mentor login →</small></Link>
              <Link to="/admin"><small>Admin login →</small></Link>
            </span>
          </div>
        </form>
      </div>

      <section className="bento-grid">
        {pillars.map(([icon, title, desc]) => (
          <div key={title} className="card bento-card">
            <div className="bento-icon"><Icon name={icon} size={19} /></div>
            <h3 style={{ margin: "2px 0" }}>{title}</h3>
            <small className="muted">{desc}</small>
          </div>
        ))}
      </section>
    </div>
  );
}
