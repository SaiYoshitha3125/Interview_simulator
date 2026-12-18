import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import { CelestialSwitch, HorizonScene } from "../components/HorizonScene.jsx";
import { Icon } from "../components/Icons.jsx";
import { Alert, Field } from "../components/ui.jsx";
import { ThemeToggle } from "../theme.jsx";

const logistic = (x) => 1 / (1 + Math.exp(-x));

/** Live 2PL-IRT + Kalman mini-playground in architectural sketchbook style */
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
    <div id="engine" className="playground-card">
      <div className="row between" style={{ marginBottom: 6 }}>
        <span className="sketch-note-tag" style={{ marginBottom: 0 }}>
          <Icon name="sparkles" size={14} /> LIVE 2PL-IRT · KALMAN SIMULATOR
        </span>
        <div className="diff-meter" title="Next selected question difficulty">
          <span>Next: {tierName}</span>
          <span className="diff-bars">
            {[0, 1, 2, 3, 4].map((i) => <i key={i} className={i <= tierIdx ? "on" : ""} />)}
          </span>
        </div>
      </div>

      <h3 style={{ marginTop: 4, marginBottom: 4 }}>Try the Live Adaptive Engine</h3>
      <small className="muted" style={{ display: "block" }}>
        Simulate candidate outcomes to see how item difficulty and 95% credible intervals converge in real time.
      </small>

      <div className="playground-meter-box">
        <div className="row between" style={{ fontSize: ".86em", marginBottom: 8 }}>
          <span>Estimated Ability: <strong>{pct}%</strong> <small className="muted">(95% CI: {lo}%–{hi}%)</small></span>
          <small className="mono muted">σ = {sigma.toFixed(2)} · Q#{step}</small>
        </div>
        <div className="track" style={{ height: 12 }}>
          <div className="ci" style={{ left: `${lo}%`, width: `${Math.max(4, hi - lo)}%` }} />
          <div className="marker" style={{ left: `${pct}%`, height: 18 }} />
        </div>
        <div className="row between" style={{ marginTop: 14 }}>
          <div className="row" style={{ gap: 8 }}>
            <button type="button" className="small-btn primary" onClick={() => simulate(1.0, "Pass (100%)")}>✓ Pass</button>
            <button type="button" className="small-btn" onClick={() => simulate(0.55, "Partial (55%)")}>◐ Partial</button>
            <button type="button" className="small-btn" onClick={() => simulate(0.1, "Fail (10%)")}>✗ Fail</button>
          </div>
          {step > 0 && (
            <button
              type="button"
              className="ghost small-btn"
              onClick={() => {
                setMu(0); setVarS(1); setStep(0);
                setLastMsg("Reset to neutral prior (μ = 0.0, σ = 1.0).");
              }}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      <small className="mono muted" style={{ display: "block", lineHeight: 1.55 }}>{lastMsg}</small>
    </div>
  );
}

export default function Landing() {
  const { code: urlCode } = useParams();
  const nav = useNavigate();
  const studioRef = useRef(null);
  const [cfg, setCfg] = useState({ title: "Adaptive Technical Interview", allow_open_sessions: true });
  const [courses, setCourses] = useState([]);
  const [tab, setTab] = useState(urlCode ? "guest" : "signin");
  const [activeNav, setActiveNav] = useState("home");
  const [f, setF] = useState({ name: "", email: "", password: "", invite_code: urlCode || "", course_id: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const signedIn = localStorage.getItem("student_token");

  useEffect(() => {
    api.config().then((d) => { if (d && d.title) setCfg(d); }).catch(() => {});
    api.courses().then((c) => {
      if (Array.isArray(c)) {
        setCourses(c);
        if (c.length) setF((x) => ({ ...x, course_id: x.course_id || String(c[0].id) }));
      }
    }).catch(() => {});
  }, []);

  useEffect(() => {
    if (urlCode) {
      setTab("guest");
      setF((prev) => ({ ...prev, invite_code: urlCode }));
      setTimeout(() => studioRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 120);
    }
  }, [urlCode]);

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  function scrollToSection(id) {
    setActiveNav(id);
    if (id === "home") {
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      if (tab === "guest") {
        const r = await api.start({
          name: f.name,
          email: f.email,
          invite_code: f.invite_code.trim() || null,
          course_id: f.course_id ? Number(f.course_id) : null,
        });
        localStorage.setItem("st_" + r.session_id, r.access_token);
        nav("/interview/" + r.session_id);
      } else {
        const r = tab === "register"
          ? await api.student.register({ name: f.name, email: f.email, password: f.password })
          : await api.student.login({ email: f.email, password: f.password });
        localStorage.setItem("student_token", r.token);
        localStorage.setItem("student_name", r.student.name);
        nav("/student");
      }
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusy(false);
    }
  }

  const pillars = [
    ["01", "ml", "AI Skillset & What-If Analyzer", "Classifies Big-O complexity, code quality, voice clarity, developer archetype, and multi-role readiness with Explainable AI."],
    ["02", "video", "Live Video, Whiteboard & Peer Mock", "In-app WebRTC video/audio, real-time keystroke streaming, collaborative system design canvas, and interviewer Co-Pilot."],
    ["03", "courses", "Resume Reality Check & ZPD Plan", "Upload a resume to auto-weight topics, compare claimed vs. verified skills, and match with the best mentor via TF-IDF."],
    ["04", "shield", "Ed25519 QR Certificate & Replay DVR", "Tamper-evident cryptographic audit ledger, AST plagiarism scanner, session replay DVR, and scannable PDF credentials."],
  ];

  return (
    <div id="home" className="sanctuary-page">
      {/* Floating Quiet-Place-inspired SPA Navbar */}
      <div className="sanctuary-nav-wrap">
        <header className="sanctuary-nav">
          <BrandLogo />

          <nav className="sanctuary-nav-links" aria-label="Primary navigation">
            <button
              type="button"
              className={"sanctuary-nav-link" + (activeNav === "home" ? " active" : "")}
              onClick={() => scrollToSection("home")}
            >
              Home
            </button>
            <button
              type="button"
              className={"sanctuary-nav-link" + (activeNav === "studio" ? " active" : "")}
              onClick={() => scrollToSection("studio")}
            >
              Studio &amp; Engine
            </button>
            <button
              type="button"
              className={"sanctuary-nav-link" + (activeNav === "features" ? " active" : "")}
              onClick={() => scrollToSection("features")}
            >
              Features
            </button>
            <button
              type="button"
              className={"sanctuary-nav-link" + (activeNav === "portals" ? " active" : "")}
              onClick={() => scrollToSection("portals")}
            >
              Portals
            </button>
            <Link to="/mentor" className="sanctuary-nav-link">Mentor</Link>
            <Link to="/admin" className="sanctuary-nav-link">Admin</Link>
          </nav>

          <div className="sanctuary-nav-actions">
            <ThemeToggle />
            {signedIn ? (
              <Link to="/student" className="button primary small-btn">My Dashboard →</Link>
            ) : (
              <button
                type="button"
                className="primary small-btn"
                onClick={() => scrollToSection("studio")}
              >
                Start Your Journey →
              </button>
            )}
          </div>
        </header>
      </div>

      {/* Full-bleed Illustrated Hero Sanctuary */}
      <section className="sanctuary-hero">
        <CelestialSwitch />

        <div className="sanctuary-hero-inner">
          <span className="hero-kicker">
            <span className="dot-coral" />
            2PL-IRT Adaptive Engine · 7-Dimension AI Skillset
          </span>

          <h1>{cfg.title}</h1>

          <p className="sanctuary-hero-sub">
            An intelligent coding interview studio that adapts every question to your real-time ability,
            analyzes your engineering skillset from your code &amp; voice, and issues a cryptographically verified PDF certificate.
          </p>

          {/* Quiet-Place 3-column serene summary icons */}
          <div className="hero-trio">
            <div className="hero-trio-item">
              <div className="hero-trio-icon"><Icon name="calibration" size={19} /></div>
              <strong>Adaptive Precision</strong>
              <span>2PL-IRT &amp; Kalman updates tailor every single question to your live skill level.</span>
            </div>
            <div className="hero-trio-item">
              <div className="hero-trio-icon"><Icon name="video" size={19} /></div>
              <strong>Live Studio &amp; Voice</strong>
              <span>In-app WebRTC video, shared whiteboard, peer mocks, and AI interviewer Co-Pilot.</span>
            </div>
            <div className="hero-trio-item">
              <div className="hero-trio-icon"><Icon name="shield" size={19} /></div>
              <strong>Verified Credentials</strong>
              <span>Ed25519 signed QR certificates, deterministic replay DVR, and resume reality checks.</span>
            </div>
          </div>

          <div className="hero-cta-row">
            {signedIn ? (
              <Link className="button primary hero-cta-primary" to="/student">
                Continue to my dashboard →
              </Link>
            ) : (
              <button
                type="button"
                className="primary hero-cta-primary"
                onClick={() => scrollToSection("studio")}
              >
                Start Your Journey →
              </button>
            )}
            <button
              type="button"
              className="hero-cta-secondary"
              onClick={() => scrollToSection("features")}
            >
              Explore Features
            </button>
          </div>

          {courses.length > 0 && (
            <div className="hero-course-stamps">
              {courses.map((c) => (
                <span key={c.id} className="course-stamp">{c.icon} {c.name}</span>
              ))}
            </div>
          )}
        </div>

        {/* Full-width illustrated horizon (Pine sanctuary + Aegean coastal dome + reflective water) */}
        <HorizonScene />
      </section>

      {/* Architectural coordinate bar */}
      <div className="horizon-telemetry-bar">
        <div className="horizon-telemetry-inner">
          <span><strong>01</strong> 2PL-IRT KALMAN ENGINE</span>
          <span><strong>02</strong> 7-DIMENSION AI SKILLSET &amp; XAI</span>
          <span><strong>03</strong> WEBRTC LIVE VIDEO &amp; WHITEBOARD</span>
          <span><strong>04</strong> ED25519 CRYPTOGRAPHIC PROOF</span>
        </div>
      </div>

      {/* Warm Parchment SPA Body Sections */}
      <main className="sanctuary-body">
        {/* Section 01: Interactive Studio (Start Session + Live Adaptive Engine) */}
        <section id="studio" ref={studioRef}>
          <div className="section-head">
            <div>
              <span className="section-index">01 · INTERACTIVE STUDIO</span>
              <h2>Begin your session or test the engine</h2>
            </div>
            <p>Sign in to your student workspace, start an open/invited adaptive exam, or experiment with the live IRT estimator.</p>
          </div>

          <div className="studio-split">
            <AdaptivePlayground />

            <form className="sketch-card sketch-card-accent form" onSubmit={submit}>
              <span className="sketch-note-tag">
                <Icon name="courses" size={14} /> SESSION ENTRY · STUDENT &amp; GUEST
              </span>
              <h3 style={{ marginTop: 0, marginBottom: 10 }}>Start your session</h3>

              <div className="tabs">
                {[["signin", "Sign in"], ["register", "Create account"], ["guest", "Guest / invite"]].map(([k, l]) => (
                  <button
                    type="button"
                    key={k}
                    className={tab === k ? "on" : ""}
                    onClick={() => { setTab(k); setErr(""); }}
                  >
                    {l}
                  </button>
                ))}
              </div>

              {tab !== "signin" && (
                <Field label="Full name">
                  <input value={f.name} onChange={set("name")} placeholder="Your name" />
                </Field>
              )}
              <Field label="Email">
                <input type="email" value={f.email} onChange={set("email")} placeholder="you@example.com" />
              </Field>
              {tab !== "guest" && (
                <Field label="Password" hint={tab === "register" ? "At least 8 characters" : ""}>
                  <input type="password" value={f.password} onChange={set("password")} />
                </Field>
              )}
              {tab === "guest" && (
                <>
                  <Field label={"Invite code" + (cfg.allow_open_sessions ? " (optional)" : "")}>
                    <input value={f.invite_code} onChange={set("invite_code")} placeholder="e.g. 3F9A12BC" />
                  </Field>
                  {!f.invite_code.trim() && (
                    <Field label="Course">
                      <select value={f.course_id} onChange={set("course_id")}>
                        {courses.map((c) => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
                      </select>
                    </Field>
                  )}
                </>
              )}

              <Alert>{err}</Alert>
              <button className="primary" style={{ marginTop: 8 }} disabled={busy}>
                {busy ? "Please wait…" : tab === "signin" ? "Sign in →" : tab === "register" ? "Create my account →" : "Begin adaptive interview →"}
              </button>

              {tab === "guest" && (
                <small className="muted" style={{ marginTop: 8 }}>
                  Guests can take an exam immediately. Create a free student account to save resumes, earn badges, join peer mocks, and book mentors.
                </small>
              )}

              <div className="row between" style={{ marginTop: 14, paddingTop: 12, borderTop: "1px dashed var(--line-strong)" }}>
                <small className="mono muted">Role portals:</small>
                <span className="row" style={{ gap: 12 }}>
                  <Link to="/mentor"><small>Mentor login →</small></Link>
                  <Link to="/admin"><small>Admin login →</small></Link>
                </span>
              </div>
            </form>
          </div>
        </section>

        {/* Section 02: 4 Illustrated Platform Pillars */}
        <section id="features">
          <div className="section-head">
            <div>
              <span className="section-index">02 · PLATFORM ARCHITECTURE</span>
              <h2>Built for calm, rigorous engineering interviews</h2>
            </div>
            <p>Every tool from real-time Big-O analysis to cryptographic verification lives inside one unified single-page studio.</p>
          </div>

          <div className="bento-grid">
            {pillars.map(([num, icon, title, desc]) => (
              <div key={title} className="card bento-card">
                <div className="bento-card-top">
                  <div className="bento-icon"><Icon name={icon} size={20} /></div>
                  <span className="bento-num">FIG. {num}</span>
                </div>
                <h3>{title}</h3>
                <p>{desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Section 03: Role Portals */}
        <section id="portals">
          <div className="section-head">
            <div>
              <span className="section-index">03 · WORKSPACE PORTALS</span>
              <h2>Switch seamlessly between roles</h2>
            </div>
            <p>Navigate instantly across Student, Mentor, and Admin workspaces without leaving the application.</p>
          </div>

          <div className="portal-grid">
            <a
              href="#studio"
              className="card portal-card"
              onClick={(e) => {
                e.preventDefault();
                if (signedIn) nav("/student");
                else scrollToSection("studio");
              }}
            >
              <span className="bento-num">01 · CANDIDATE</span>
              <h3 style={{ margin: 0 }}>Student Portal</h3>
              <p className="muted" style={{ margin: 0, fontSize: ".88rem" }}>
                Take adaptive tracks, upload resumes for tailored topic weighting, join peer mocks, earn XP badges, and book 1-on-1 mentors.
              </p>
              <span className="portal-card-arrow">{signedIn ? "Open my dashboard →" : "Sign in or take guest exam →"}</span>
            </a>

            <Link to="/mentor" className="card portal-card">
              <span className="bento-num">02 · INTERVIEWER</span>
              <h3 style={{ margin: 0 }}>Mentor Portal</h3>
              <p className="muted" style={{ margin: 0, fontSize: ".88rem" }}>
                Host live coding interviews with real-time editor streaming, shared whiteboard, WebRTC video, and AI Co-Pilot follow-up probes.
              </p>
              <span className="portal-card-arrow">Enter Mentor Studio →</span>
            </Link>

            <Link to="/admin" className="card portal-card">
              <span className="bento-num">03 · GOVERNANCE</span>
              <h3 style={{ margin: 0 }}>Admin Console</h3>
              <p className="muted" style={{ margin: 0, fontSize: ".88rem" }}>
                Manage courses, question banks, IRT calibration, ML skillset analytics, live rooms, cryptographic audit reports, and invites.
              </p>
              <span className="portal-card-arrow">Open Admin Console →</span>
            </Link>
          </div>
        </section>
      </main>

      {/* Minimal Editorial Footer */}
      <footer className="sanctuary-footer">
        <div className="sanctuary-footer-inner">
          <BrandLogo compact />
          <small className="mono muted">
            Adaptive Technical Interview &amp; AI Skillset Studio · Click the logo anytime to return home.
          </small>
          <div className="row" style={{ gap: 10 }}>
            <Link to="/mentor"><small className="mono">Mentor</small></Link>
            <Link to="/admin"><small className="mono">Admin</small></Link>
            <ThemeToggle compact />
          </div>
        </div>
      </footer>
    </div>
  );
}
