import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { SkeletonCards, useToast } from "../components/Effects.jsx";
import SkillsetPanel from "../components/SkillsetPanel.jsx";
import { Alert, fmtDate, useLoad } from "../components/ui.jsx";
import { useColors } from "../theme.jsx";
import JoinButton from "./JoinButton.jsx";

export default function Dashboard({ me }) {
  const nav = useNavigate();
  const colors = useColors();
  const toast = useToast();
  const courses = useLoad(() => api.student.courses(), []);
  const bookings = useLoad(() => api.student.bookings(), []);
  const scheduled = useLoad(() => api.student.liveInterviews(), []);
  const results = useLoad(() => api.student.results(), []);
  const skillset = useLoad(() => api.student.skillset(), []);
  const recs = useLoad(() => api.student.recommendations(), []);
  const badges = useLoad(() => api.student.badges(), []);
  const resume = useLoad(() => api.student.resume(), []);

  const [tab, setTab] = useState("overview"); // overview | skillset | resume
  const [err, setErr] = useState("");
  const [uploading, setUploading] = useState(false);
  const [useResume, setUseResume] = useState(true);
  const [busy, setBusy] = useState(0);

  async function onResumeFile(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true); setErr("");
    try {
      const r = await api.student.uploadResumeFile(file);
      toast(`Resume "${r.filename}" parsed (${r.claimed_skills.length} skill tracks detected)`);
      resume.reload();
    } catch (ex) { setErr(ex.message); toast(ex.message, "error"); } finally { setUploading(false); e.target.value = ""; }
  }

  async function start(c) {
    setBusy(c.id); setErr("");
    try {
      const r = await api.student.startExam(c.id, useResume);
      localStorage.setItem("st_" + r.session_id, r.access_token);
      nav("/interview/" + r.session_id);
    } catch (e) { setErr(e.message); toast(e.message, "error"); } finally { setBusy(0); }
  }

  async function joinScheduled(si) {
    setErr("");
    try {
      const r = await api.student.joinLiveInterview(si.id);
      localStorage.setItem("st_" + r.session_id, r.access_token);
      nav("/interview/" + r.session_id);
    } catch (e) { setErr(e.message); toast(e.message, "error"); }
  }

  const upcoming = (bookings.data || []).filter((b) => b.status === "booked" && new Date(b.end_at) > new Date()).reverse().slice(0, 3);
  const upcomingLive = (scheduled.data || []).filter((si) => si.status === "live" || (si.status === "scheduled" && new Date(si.end_at) > new Date())).slice(0, 3);
  const xpInLevel = badges.data ? (badges.data.xp % 250) : 0;

  return (
    <>
      <section className="hero-banner">
        <div>
          <span className="tag open" style={{ marginBottom: 6 }}>
            {skillset.data?.archetype?.name || "Student Workspace"}
          </span>
          <h1 style={{ margin: "2px 0 4px" }}>Welcome back, {me.name.split(" ")[0]}</h1>
          <small className="muted">
            {resume.data?.uploaded
              ? `Resume active (${resume.data.filename}) · ${resume.data.claimed_skills?.length || 0} skills auto-weighted`
              : "Pick a track below, upload your resume for tailored weighting, or launch a peer mock interview."}
          </small>
        </div>

        <div className="hero-kpis">
          <div className="hero-kpi">
            <strong>{skillset.data?.analyzed_answers ? `${skillset.data.overall_skill_index}/100` : "—"}</strong>
            <small>AI Skill Index</small>
          </div>
          <div className="hero-kpi">
            <strong>{(results.data || []).length}</strong>
            <small>Exams Taken</small>
          </div>
          <div className="hero-kpi" style={{ minWidth: 145 }}>
            <strong>Lvl {badges.data?.level || 1} · {badges.data?.xp || 0} XP</strong>
            <div className="comp-track" style={{ marginTop: 4 }}>
              <div className="comp-fill" style={{ width: `${Math.round((xpInLevel / 250) * 100)}%` }} />
            </div>
            <small>{badges.data?.earned_count || 0}/{badges.data?.total_badges || 10} badges</small>
          </div>
        </div>
      </section>

      <div className="row between" style={{ marginBottom: 4 }}>
        <div className="seg-tabs">
          <button type="button" className={tab === "overview" ? "on" : ""} onClick={() => setTab("overview")}>
            Courses &amp; Schedule
          </button>
          <button type="button" className={tab === "skillset" ? "on" : ""} onClick={() => setTab("skillset")}>
            AI Skillset &amp; Study Path
          </button>
          <button type="button" className={tab === "resume" ? "on" : ""} onClick={() => setTab("resume")}>
            Resume &amp; Badges ({badges.data?.earned_count || 0})
          </button>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <Link className="button small-btn" to="/student/peer">🤝 Peer Mock</Link>
          <Link className="button small-btn" to="/student/mentors">🎓 Book Mentor</Link>
        </div>
      </div>

      <Alert>{err || courses.error}</Alert>

      {tab === "overview" && (
        <>
          {!courses.data ? (
            <SkeletonCards count={3} />
          ) : (
            <div className="grid cards">
              {courses.data.map((c) => (
                <div key={c.id} className="card course-card">
                  <div className="row between">
                    <span className="icon">{c.icon}</span>
                    {c.best_score !== null && c.best_score !== undefined && (
                      <span className="tag pass">Best {c.best_score}%</span>
                    )}
                  </div>
                  <h3 style={{ margin: "2px 0" }}>{c.name}</h3>
                  <p className="muted grow" style={{ margin: 0 }}>{c.description}</p>
                  <div className="ml-chips">{c.subjects.map((s) => <span key={s} className="tag">{s}</span>)}</div>
                  <small className="muted">
                    {c.n_questions} adaptive questions{c.attempts ? ` · ${c.attempts} attempt${c.attempts > 1 ? "s" : ""}` : ""}
                  </small>
                  <button className="primary" disabled={busy === c.id} onClick={() => start(c)}>
                    {c.active_session_id ? "Resume exam →" : c.attempts ? "Retake adaptive exam →" : "Start adaptive exam →"}
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="grid two">
            <div className="card">
              <div className="row between"><h3>Upcoming Live Sessions</h3><Link to="/student/mentors">Book one →</Link></div>
              {upcomingLive.length === 0 && upcoming.length === 0 && (
                <p className="muted">Nothing scheduled. Book a 1-on-1 mentor session or create a <Link to="/student/peer">Peer Mock room</Link>.</p>
              )}
              {upcomingLive.map((si) => (
                <div key={"si-" + si.id} className="row between" style={{ padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
                  <span>
                    <span className="tag active" style={{ marginRight: 6 }}>Live interview</span>
                    <strong>{si.course}</strong>
                    <br /><small className="muted">{fmtDate(si.scheduled_at)} · with {si.interviewer_name}</small>
                  </span>
                  {si.can_join_now || si.status === "live" ? (
                    <button className="primary small-btn" onClick={() => joinScheduled(si)}>Join live</button>
                  ) : (
                    <Link className="button small-btn" to="/student/meetings">Details</Link>
                  )}
                </div>
              ))}
              {upcoming.map((b) => (
                <div key={b.id} className="row between" style={{ padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
                  <span>
                    {b.session_type === "live_interview" && <span className="tag active" style={{ marginRight: 6 }}>Live coding</span>}
                    <strong>{b.mentor_name}</strong><br /><small className="muted">{fmtDate(b.start_at)}{b.topic ? " · " + b.topic : ""}</small>
                  </span>
                  <JoinButton b={b} onError={setErr} />
                </div>
              ))}
            </div>

            <div className="card">
              <div className="row between"><h3>Recent Exam Results</h3><Link to="/student/results">All results →</Link></div>
              {(results.data || []).length === 0 && <p className="muted">No exams taken yet. Pick a course above to start.</p>}
              {(results.data || []).slice(0, 4).map((r) => (
                <div key={r.id} className="row between" style={{ padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
                  <span><strong>{r.course_name}</strong><br /><small className="muted">{fmtDate(r.completed_at)}</small></span>
                  <span className="row" style={{ gap: 6 }}>
                    <span className={"tag " + r.grade}>{r.grade}</span>
                    <strong>{r.score}%</strong>
                    <Link className="button small-btn" to={"/report/" + r.session_id}>Report</Link>
                  </span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      {tab === "skillset" && (
        <>
          {skillset.data ? (
            <SkillsetPanel
              ml={skillset.data}
              title={`My AI Skillset Profile (${skillset.data.analyzed_answers || 0} answers analyzed)`}
            />
          ) : (
            <SkeletonCards count={2} />
          )}

          {recs.data && (recs.data.study_plan?.length > 0 || recs.data.recommended_mentors?.length > 0) && (
            <div className="grid two">
              <div className="card">
                <h3>Personalized Study Path (ZPD Planner)</h3>
                <small className="muted">Targets topics just above your current ability level (b* ≈ μ + 0.3) to maximize learning velocity.</small>
                {(recs.data.study_plan || []).map((sp) => (
                  <div key={sp.subject_id} style={{ padding: "10px 0", borderBottom: "1px solid var(--line)" }}>
                    <div className="row between">
                      <strong>{sp.subject} <small className="muted">({sp.course})</small></strong>
                      <span className={"tag " + (sp.priority === "High" ? "fail" : sp.priority === "Medium" ? "partial" : "open")}>
                        {sp.priority} priority
                      </span>
                    </div>
                    <small className="muted">{sp.drill}</small>
                    {sp.recommended_questions?.length > 0 && (
                      <div className="ml-chips">
                        <small className="muted">Next practice:</small>
                        {sp.recommended_questions.map((q) => (
                          <span key={q.id} className="tag">{q.title} (b={q.difficulty})</span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <div className="card">
                <div className="row between">
                  <h3>AI-Matched Mentors (TF-IDF Cosine Match)</h3>
                  <Link to="/student/mentors">All mentors →</Link>
                </div>
                {(recs.data.recommended_mentors || []).length === 0 && (
                  <p className="muted">No active mentors available right now.</p>
                )}
                {(recs.data.recommended_mentors || []).map((m) => {
                  const qs = new URLSearchParams({
                    mentor_id: String(m.mentor_id),
                    ...(m.suggested_course_id ? { course_id: String(m.suggested_course_id) } : {}),
                    ...(m.suggested_topic ? { topic: m.suggested_topic } : {}),
                  }).toString();
                  return (
                    <div key={m.mentor_id} style={{ padding: "10px 0", borderBottom: "1px solid var(--line)" }}>
                      <div className="row between">
                        <strong>{m.mentor_name}</strong>
                        <span className="tag pass">{m.match_pct}% match</span>
                      </div>
                      <small className="muted" style={{ display: "block", margin: "3px 0 7px" }}>{m.reason}</small>
                      <div className="row between">
                        <small className="muted">{m.free_slots} free slots · {m.suggested_topic}</small>
                        <Link className="button small-btn primary" to={`/student/mentors?${qs}`}>Book mentor</Link>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </>
      )}

      {tab === "resume" && (
        <div className="grid two">
          <div className="card">
            <h3>Resume-to-Interview Skill Matcher</h3>
            <small className="muted" style={{ display: "block", marginBottom: 12 }}>
              Upload a PDF or text resume to automatically tailor interview topic weights and unlock "Claimed vs. Verified Skills" on your final report.
            </small>
            <label className="dropzone">
              <strong style={{ display: "block", marginBottom: 4 }}>
                {uploading ? "Analyzing your resume…" : "📄 Click to upload Resume (.pdf, .txt, .md)"}
              </strong>
              <small className="muted">Max 5 MB · Extracted privately for skill weighting</small>
              <input type="file" accept=".pdf,.txt,.md" onChange={onResumeFile} style={{ display: "none" }} />
            </label>

            {resume.data?.uploaded && (
              <div style={{ marginTop: 14 }}>
                <div className="row between" style={{ marginBottom: 8 }}>
                  <span><strong>{resume.data.filename}</strong> <small className="muted">({resume.data.word_count} words)</small></span>
                  <label className="row" style={{ gap: 6, fontSize: ".85em" }}>
                    <input type="checkbox" checked={useResume} onChange={(e) => setUseResume(e.target.checked)} />
                    Auto-weight exams
                  </label>
                </div>
                <div className="ml-chips">
                  {(resume.data.claimed_skills || []).map((sk) => <span key={sk} className="tag open">{sk}</span>)}
                </div>
              </div>
            )}
          </div>

          <div className="card">
            <div className="row between">
              <h3 style={{ margin: 0 }}>Skill Badges &amp; Growth Trend</h3>
              {badges.data && <span className="tag pass">Level {badges.data.level} · {badges.data.xp} XP</span>}
            </div>
            {badges.data?.trend?.length >= 2 && (
              <ResponsiveContainer width="100%" height={155}>
                <LineChart data={badges.data.trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
                  <XAxis dataKey="exam" stroke={colors.muted} />
                  <YAxis domain={[0, 100]} stroke={colors.muted} />
                  <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--grid)", color: "var(--text)" }} />
                  <Line type="monotone" dataKey="score" name="Score %" stroke={colors.brand} strokeWidth={2.5} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
            <div className="badge-grid">
              {(badges.data?.badges || []).map((b) => {
                const pct = b.target ? Math.round((Math.min(b.current || 0, b.target) / b.target) * 100) : (b.earned ? 100 : 0);
                return (
                  <div key={b.id} className={"badge-pill " + (b.earned ? "earned" : "locked")}>
                    <div className="row between">
                      <strong style={{ fontSize: ".85em" }}>{b.title}</strong>
                      {b.target > 1 && <small className="mono muted">{b.current || 0}/{b.target}</small>}
                    </div>
                    <small className="muted">{b.description}</small>
                    <div className="comp-track" style={{ marginTop: 4, height: 5 }}>
                      <div className={"comp-fill " + (b.earned ? "ok" : "")} style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
