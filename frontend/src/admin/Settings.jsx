import { useEffect, useState } from "react";
import { api } from "../api.js";
import { Alert, Field, useLoad } from "../components/ui.jsx";

const GROUPS = [
  ["General", [["title", "Interview title"], ["allow_open_sessions", "Allow candidates to start without an invite code"],
    ["show_skills_during_interview", "Show the live skill panel to candidates"], ["show_rationale_to_candidate", "Show 'why this question' to candidates"]]],
  ["Stopping rules", [["n_max", "Maximum questions per interview"], ["sigma_stop", "Stop early when every subject's uncertainty σ is below"]]],
  ["Belief engine", [["R0", "Base observation noise R₀ (higher = slower, steadier updates)"], ["sigma_min", "Minimum σ (prevents false certainty)"],
    ["prior_mu", "Prior mean μ₀"], ["prior_sigma", "Prior σ₀"], ["m_random", "Random choice among the top-m questions"],
    ["use_covariance_propagation", "Propagate cross-subject evidence via learned Σ covariance matrix"]]],
  ["Scoring weights", [["w_test", "Weight of tests passed (wT)"], ["w_approach", "Weight of approach alignment (wA)"], ["w_eff", "Weight of efficiency (wE)"], ["edge_weight", "Default weight of edge-case tests"]]],
  ["Reliability / telemetry", [["omega_min", "Minimum reliability ω"], ["coverage_full_weight", "Test weight that counts as full coverage"],
    ["paste_flag_ratio", "Flag when pasted share of code ≥"], ["paste_flag_edits", "…and fewer than this many edits"]]],
  ["Browser proctoring & lockdown", [["proctor_fullscreen", "Require fullscreen mode and log fullscreen exits"],
    ["proctor_disable_paste", "Warn and flag paste events during proctored exams"],
    ["proctor_webcam_check", "Enable client-side webcam presence monitoring"]]],
  ["Marks, grades and pass mark", [["score_method", "Headline score is based on"], ["marks_per_question", "Marks available per question"], ["pass_mark", "Pass mark (score %)"], ["grade_a", "Grade A from (score %)"],
    ["grade_b", "Grade B from"], ["grade_c", "Grade C from"], ["grade_d", "Grade D from (below = F)"], ["max_attempts_per_course", "Max attempts per student per course (0 = unlimited)"]]],
  ["Mentor booking", [["booking_min_notice_minutes", "Close bookings this many minutes before a session"], ["max_upcoming_bookings", "Max upcoming sessions per student"]]],
  ["Calibration", [["calibration_min_n", "Minimum answers before suggesting a difficulty change"], ["calibration_gamma", "Adjustment strength γ"]]],
];

export default function Settings() {
  const { data, error } = useLoad(() => api.admin.get("/settings"), []);
  const [f, setF] = useState(null);
  const [msg, setMsg] = useState({ kind: "ok", text: "" });
  useEffect(() => { if (data) setF(data); }, [data]);
  if (!f) return <div className="page"><Alert>{error}</Alert></div>;

  async function save() {
    try { setF(await api.admin.put("/settings", f)); setMsg({ kind: "ok", text: "Saved. New interviews use these values; running interviews keep the settings they started with." }); }
    catch (e) { setMsg({ kind: "error", text: e.message }); }
  }
  return (
    <div className="page">
      <h1>Settings</h1>
      <Alert kind={msg.kind}>{msg.text}</Alert>
      {GROUPS.map(([title, fields]) => (
        <div className="card" key={title}>
          <h3>{title}</h3>
          <div className="grid two">
            {fields.map(([k, label]) => (
              <Field key={k} label={label}>
                {k === "score_method"
                  ? <select value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}><option value="performance">Marks earned (harder questions count more)</option><option value="ability">Adaptive ability estimate</option></select>
                  : typeof data[k] === "boolean"
                  ? <input type="checkbox" checked={!!f[k]} onChange={(e) => setF({ ...f, [k]: e.target.checked })} />
                  : <input type={typeof data[k] === "number" ? "number" : "text"} step="any" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />}
              </Field>
            ))}
          </div>
        </div>
      ))}
      <button className="primary" onClick={save}>Save settings</button>
    </div>
  );
}
