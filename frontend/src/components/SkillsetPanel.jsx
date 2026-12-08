import { useMemo, useState } from "react";
import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer } from "recharts";
import { useColors } from "../theme.jsx";

function barTone(score) {
  if (score >= 72) return "ok";
  if (score >= 48) return "warn";
  return "bad";
}

function levelTag(level) {
  if (level === "Strong fit") return "pass";
  if (level === "Moderate fit") return "partial";
  return "fail";
}

const ROLE_WEIGHTS = {
  sde: [0.30, 0.25, 0.18, 0.12, 0.08, 0.07],
  algo_backend: [0.28, 0.34, 0.16, 0.10, 0.06, 0.06],
  python_dev: [0.22, 0.14, 0.18, 0.26, 0.12, 0.08],
  sql_data: [0.25, 0.12, 0.24, 0.18, 0.11, 0.10],
};

function WhatIfSimulator({ ml }) {
  const baseScores = useMemo(() => (ml.competencies || []).map((c) => Number(c.score) || 50), [ml.competencies]);
  const [sim, setSim] = useState(baseScores);

  const changed = sim.some((v, i) => Math.abs(v - baseScores[i]) >= 1);

  const projectedRoles = (ml.role_readiness || []).map((r) => {
    const w = ROLE_WEIGHTS[r.key] || [1 / 6, 1 / 6, 1 / 6, 1 / 6, 1 / 6, 1 / 6];
    let delta = 0;
    for (let i = 0; i < Math.min(w.length, sim.length); i++) {
      delta += w[i] * (sim[i] - baseScores[i]);
    }
    const nextPct = Math.max(5, Math.min(99, Math.round((r.readiness_pct + delta * 1.05) * 10) / 10));
    const diff = Math.round((nextPct - r.readiness_pct) * 10) / 10;
    return { ...r, nextPct, diff };
  });

  const avgSim = Math.round(sim.reduce((a, b) => a + b, 0) / Math.max(1, sim.length));

  return (
    <div className="whatif-box">
      <div className="row between" style={{ marginBottom: 8 }}>
        <div>
          <strong style={{ fontSize: ".95em" }}>🎯 Interactive "What-If" Career Readiness Simulator</strong>
          <small className="muted" style={{ display: "block" }}>
            Drag any skill slider to preview how improving specific competencies boosts your job readiness.
          </small>
        </div>
        <div className="row" style={{ gap: 6 }}>
          <span className="tag open">Projected Index: {avgSim}/100</span>
          {changed && <button type="button" className="small-btn" onClick={() => setSim(baseScores)}>Reset</button>}
        </div>
      </div>

      <div className="grid two">
        <div className="comp-list">
          {(ml.competencies || []).map((c, idx) => {
            const d = Math.round(sim[idx] - baseScores[idx]);
            return (
              <div key={c.key} className="comp-row">
                <div className="row between" style={{ fontSize: ".84em" }}>
                  <span>{c.label}</span>
                  <span>
                    <strong>{Math.round(sim[idx])}</strong>
                    {d !== 0 && (
                      <small style={{ marginLeft: 5, color: d > 0 ? "var(--ok)" : "var(--bad)", fontWeight: 700 }}>
                        ({d > 0 ? "+" : ""}{d})
                      </small>
                    )}
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={Math.round(sim[idx])}
                  onChange={(e) => {
                    const next = [...sim];
                    next[idx] = Number(e.target.value);
                    setSim(next);
                  }}
                />
              </div>
            );
          })}
        </div>

        <div className="role-grid" style={{ alignContent: "start", margin: 0 }}>
          {projectedRoles.map((r) => (
            <div key={r.key || r.role} className="role-card">
              <strong>{r.role}</strong>
              <div className="row between">
                <span className="role-pct">{r.nextPct}%</span>
                {r.diff !== 0 && (
                  <span className={"tag " + (r.diff > 0 ? "pass" : "fail")}>
                    {r.diff > 0 ? "+" : ""}{r.diff}%
                  </span>
                )}
              </div>
              <div className="comp-track" style={{ marginTop: 6 }}>
                <div className={"comp-fill " + barTone(r.nextPct)} style={{ width: `${r.nextPct}%` }} />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function SkillsetPanel({ ml, showIntegrity = false, showMultivariate = false, title = "AI Skillset & Role-Readiness Analysis" }) {
  const colors = useColors();
  const [showWhatIf, setShowWhatIf] = useState(false);
  if (!ml) return null;

  const hasAnswers = (ml.analyzed_answers || 0) > 0;
  const comm = ml.communication_summary;
  const radarData = [
    ...(ml.competencies || []).map((c) => ({
      label: c.label.replace(" & ", " / "),
      score: c.score,
    })),
    ...(comm?.has_voice ? [{ label: "Communication", score: comm.communication_score }] : []),
  ];
  const mv = ml.multivariate_kalman;
  const integ = ml.integrity_summary;

  return (
    <div className="card">
      <div className="row between" style={{ marginBottom: 6 }}>
        <div>
          <h3 style={{ marginBottom: 2 }}>{title}</h3>
          <small className="muted">{ml.summary}</small>
        </div>
        <div className="ml-chips">
          {ml.archetype?.name && <span className="tag open">{ml.archetype.name}</span>}
          {hasAnswers && <span className="tag pass">Skill Index {ml.overall_skill_index}/100</span>}
          {showIntegrity && integ && (
            <span className={"tag risk-" + (integ.risk_level || "low")}>
              Integrity {integ.avg_authenticity}% ({integ.risk_level})
            </span>
          )}
          {hasAnswers && (
            <button type="button" className={"small-btn" + (showWhatIf ? " primary" : "")} onClick={() => setShowWhatIf((v) => !v)}>
              {showWhatIf ? "Hide What-If" : "🎯 What-If Simulator"}
            </button>
          )}
        </div>
      </div>

      {!hasAnswers ? (
        <p className="muted" style={{ margin: "8px 0 0" }}>
          Submit answers in an interview to unlock the 6-dimension competency radar, developer archetype, What-If career simulator, and XAI role readiness breakdown.
        </p>
      ) : (
        <>
          {ml.archetype?.description && (
            <p className="muted" style={{ marginTop: 4, fontSize: ".9em" }}>{ml.archetype.description}</p>
          )}

          {showWhatIf && <WhatIfSimulator ml={ml} />}

          <div className="grid two" style={{ marginTop: 12 }}>
            <div>
              <h4>Engineering Competencies</h4>
              <div className="comp-list">
                {(ml.competencies || []).map((c) => (
                  <div key={c.key} className="comp-row">
                    <div className="row between" style={{ fontSize: ".88em" }}>
                      <span>{c.label}</span>
                      <strong>{c.score}/100</strong>
                    </div>
                    <div className="comp-track">
                      <div className={"comp-fill " + barTone(c.score)} style={{ width: `${Math.min(100, Math.max(0, c.score))}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <h4>Competency Radar</h4>
              <ResponsiveContainer width="100%" height={225}>
                <RadarChart data={radarData}>
                  <PolarGrid stroke={colors.grid} />
                  <PolarAngleAxis dataKey="label" tick={{ fill: colors.muted, fontSize: 10 }} />
                  <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                  <Radar dataKey="score" stroke={colors.brand} fill={colors.brand} fillOpacity={0.32} isAnimationActive={false} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {ml.role_readiness?.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <h4>Role Readiness Predictions (ML Classifier)</h4>
              <div className="role-grid">
                {ml.role_readiness.map((r) => (
                  <div key={r.key || r.role} className="role-card">
                    <div className="row between">
                      <strong>{r.role}</strong>
                      <span className={"tag " + levelTag(r.level)}>{r.level}</span>
                    </div>
                    <div className="role-pct">{r.readiness_pct}%</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {ml.xai_drivers?.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <h4>Explainable AI (XAI) — Top Skill Drivers</h4>
              <div className="xai-list">
                {ml.xai_drivers.map((d) => (
                  <div key={d.key || d.feature} className={"xai-card " + d.direction}>
                    <div>
                      <strong>{d.feature}</strong>
                      <small className="muted" style={{ marginLeft: 8 }}>Score: {d.score}/100</small>
                      {d.detail && <div><small className="muted">{d.detail}</small></div>}
                    </div>
                    <span className={"tag " + (d.direction === "positive" ? "pass" : "fail")}>
                      {d.impact >= 0 ? "+" : ""}{d.impact}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid two" style={{ marginTop: 12 }}>
            <div>
              <h4>Key Strengths</h4>
              {ml.strengths?.length ? (
                <ul style={{ margin: "4px 0", paddingLeft: 18 }}>
                  {ml.strengths.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              ) : <p className="muted">Complete more questions to surface clear strengths.</p>}
            </div>
            <div>
              <h4>Priority Growth Areas</h4>
              {ml.weaknesses?.length ? (
                <ul style={{ margin: "4px 0", paddingLeft: 18 }}>
                  {ml.weaknesses.map((w, i) => <li key={i}>{w}</li>)}
                </ul>
              ) : <p className="muted">No major weaknesses detected across submitted answers.</p>}
            </div>
          </div>

          {ml.subject_mastery?.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <h4>Answer-Derived Subject Mastery</h4>
              <table className="tight">
                <thead>
                  <tr><th>Subject</th><th>Answers</th><th>Mastery</th><th>Dominant Big-O</th><th>Status</th></tr>
                </thead>
                <tbody>
                  {ml.subject_mastery.map((sm) => (
                    <tr key={sm.subject_id}>
                      <td>{sm.subject}</td>
                      <td>{sm.answers}</td>
                      <td><strong>{sm.mastery_pct}%</strong></td>
                      <td><span className="tag open">{sm.dominant_big_o}</span></td>
                      <td><span className={"tag " + (sm.status === "Strong" ? "pass" : sm.status === "Proficient" ? "partial" : "fail")}>{sm.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {(ml.complexity_distribution?.length > 0 || ml.dominant_approaches?.length > 0) && (
            <div className="ml-chips" style={{ marginTop: 10 }}>
              <small className="muted">Predicted Big-O:</small>
              {(ml.complexity_distribution || []).map((b) => (
                <span key={b.big_o} className="tag">{b.big_o} ×{b.count}</span>
              ))}
              {ml.dominant_approaches?.length > 0 && (
                <>
                  <small className="muted" style={{ marginLeft: 8 }}>Patterns:</small>
                  {ml.dominant_approaches.map((a) => (
                    <span key={a.approach} className="tag open">{a.approach} ({a.count})</span>
                  ))}
                </>
              )}
            </div>
          )}

          {comm?.has_voice && (
            <div className="card" style={{ marginTop: 12, background: "var(--panel-2)" }}>
              <div className="row between">
                <h4 style={{ margin: 0 }}>🎙️ Voice &amp; Technical Communication Analyzer (7th Dimension)</h4>
                <span className="tag pass">Communication {comm.communication_score}/100</span>
              </div>
              <div className="ml-chips" style={{ marginTop: 6 }}>
                <span className="tag">Clarity: {comm.avg_clarity_score}/100</span>
                <span className="tag">Code Alignment: {comm.avg_alignment_score}/100</span>
                <span className="tag">Filler Rate: {comm.avg_filler_rate_pct}%</span>
                <span className="tag">{comm.voice_answers} spoken explanation(s)</span>
              </div>
              {comm.detected_terms?.length > 0 && (
                <small className="muted" style={{ display: "block", marginTop: 4 }}>
                  Detected technical concepts: {comm.detected_terms.join(", ")}
                </small>
              )}
              {comm.feedback?.length > 0 && (
                <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                  {comm.feedback.map((f, i) => <li key={i}><small>{f}</small></li>)}
                </ul>
              )}
            </div>
          )}

          {showMultivariate && mv?.subjects?.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div className="row between">
                <h4>Multivariate Correlated Kalman Filter (Σ-Coupled)</h4>
                <span className="tag pass">Avg σ reduction: {mv.uncertainty_reduction_pct}%</span>
              </div>
              <small className="muted">
                Propagating evidence across correlated subjects shrinks credible intervals even on subjects with fewer direct questions.
              </small>
              <table className="tight" style={{ marginTop: 6 }}>
                <thead>
                  <tr><th>Subject</th><th>Asked</th><th>Univariate σ</th><th>Multivariate Σ Estimate (±σ)</th><th>Uncertainty Saved</th></tr>
                </thead>
                <tbody>
                  {mv.subjects.map((sub) => (
                    <tr key={sub.subject_id}>
                      <td>{sub.subject}</td>
                      <td>{sub.n}</td>
                      <td>±{sub.sigma_1d}</td>
                      <td><strong>{sub.pct_mv}%</strong> (±{sub.sigma_mv})</td>
                      <td><span className={"tag " + (sub.uncertainty_saved_pct > 2 ? "pass" : "")}>{sub.uncertainty_saved_pct}%</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
