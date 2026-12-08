import { Fragment, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Alert, useLoad } from "../components/ui.jsx";
import { useColors } from "../theme.jsx";

function corrStyle(val) {
  const intensity = Math.min(0.45, Math.max(0.04, Math.abs(val) * 0.42));
  return {
    background: val >= 0
      ? `color-mix(in srgb, var(--brand) ${Math.round(intensity * 100)}%, transparent)`
      : `color-mix(in srgb, var(--bad) ${Math.round(intensity * 100)}%, transparent)`,
    fontWeight: val >= 0.5 ? 700 : 400,
  };
}

export default function MLAnalytics() {
  const { data, error, reload } = useLoad(() => api.admin.get("/ml/overview"), []);
  const plag = useLoad(() => api.admin.get("/ml/plagiarism"), []);
  const logs = useLoad(() => api.admin.get("/audit-logs?limit=40"), []);
  const colors = useColors();
  const [openStudent, setOpenStudent] = useState(null);
  const [openPair, setOpenPair] = useState(null);

  if (error) return <div className="page"><Alert>{error}</Alert></div>;
  if (!data) return <div className="page muted">Loading ML models &amp; skillset intelligence…</div>;

  const cq = data.models?.complexity_and_quality || {};
  const bi = data.models?.behavioral_integrity || {};
  const sk = data.models?.skillset_and_readiness || {};
  const cov = data.covariance || { subjects: [], matrix: [] };
  const profiles = data.student_profiles || [];
  const roleAucs = Object.entries(sk.role_cv_roc_auc || {});

  return (
    <div className="page wide-page">
      <div className="row between">
        <div>
          <h1>ML Models &amp; Student Skillset Analyzer</h1>
          <p className="muted" style={{ margin: 0 }}>
            Live model validation metrics, AST Big-O feature importances, learned cross-subject covariance matrix (Σ), and student skillset classification.
          </p>
        </div>
        <button onClick={reload}>Refresh analytics</button>
      </div>

      <div className="grid cards" style={{ marginTop: 14 }}>
        <div className="card stat">
          <b>{Math.round((cq.cv_accuracy || 0) * 1000) / 10}%</b>
          <span>Big-O RF CV Accuracy</span>
          <small className="muted" style={{ display: "block" }}>Macro-F1: {cq.cv_macro_f1} ({cq.samples} samples)</small>
        </div>
        <div className="card stat">
          <b>{cq.quality_cv_r2}</b>
          <span>Code Quality GBR R²</span>
          <small className="muted" style={{ display: "block" }}>GradientBoostingRegressor</small>
        </div>
        <div className="card stat">
          <b>{bi.cv_roc_auc}</b>
          <span>Integrity ROC-AUC</span>
          <small className="muted" style={{ display: "block" }}>IsolationForest + LR (F1: {bi.cv_f1})</small>
        </div>
        <div className="card stat">
          <b>{roleAucs.length ? (roleAucs.reduce((a, [, v]) => a + v, 0) / roleAucs.length).toFixed(3) : "—"}</b>
          <span>Skillset Role Avg AUC</span>
          <small className="muted" style={{ display: "block" }}>KMeans ({sk.archetypes?.length || 5} archetypes) + 4 Role LR</small>
        </div>
      </div>

      <div className="grid two">
        <div className="card">
          <h3>Big-O Classifier — Top AST &amp; Runtime Feature Importances</h3>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={cq.feature_importances || []} layout="vertical" margin={{ left: 30, right: 16 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
              <XAxis type="number" stroke={colors.muted} />
              <YAxis type="category" dataKey="feature" width={115} stroke={colors.muted} tick={{ fontSize: 12 }} />
              <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--grid)", color: "var(--text)" }} />
              <Bar dataKey="importance" fill={colors.brand} radius={[0, 4, 4, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="card">
          <h3>Multi-Role Readiness &amp; Integrity Model Details</h3>
          <h4 style={{ marginTop: 8 }}>Role-Readiness Classifiers (5-Fold CV ROC-AUC)</h4>
          <div className="ml-chips">
            {roleAucs.map(([role, auc]) => (
              <span key={role} className="tag pass">{role.replace("_", " ").toUpperCase()}: {auc}</span>
            ))}
          </div>
          <h4 style={{ marginTop: 12 }}>Developer Archetypes (K-Means Clusters)</h4>
          <div className="ml-chips">
            {(sk.archetypes || []).map((a) => <span key={a} className="tag open">{a}</span>)}
          </div>
          <h4 style={{ marginTop: 12 }}>Top Behavioral Integrity Weights</h4>
          <div className="ml-chips">
            {(bi.feature_weights || []).slice(0, 5).map((fw) => (
              <span key={fw.feature} className={"tag " + (fw.weight >= 0 ? "pass" : "fail")}>
                {fw.feature}: {fw.weight >= 0 ? "+" : ""}{fw.weight}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="row between">
          <div>
            <h3 style={{ margin: 0 }}>Learned Cross-Subject Covariance Matrix (Σ)</h3>
            <small className="muted">
              Shrinkage-blended prior + empirical correlations across {cov.empirical_sessions || 0} completed sessions (α = {cov.blend_alpha ?? 0}). Powers Multivariate Kalman uncertainty reduction.
            </small>
          </div>
        </div>
        {cov.subjects?.length > 0 && (
          <div style={{ overflowX: "auto", marginTop: 8 }}>
            <table className="cov-table tight">
              <thead>
                <tr>
                  <th>Subject</th>
                  {cov.subjects.map((s) => <th key={s}>{s}</th>)}
                </tr>
              </thead>
              <tbody>
                {cov.subjects.map((rowName, i) => (
                  <tr key={rowName}>
                    <td>{rowName}</td>
                    {(cov.matrix[i] || []).map((val, j) => (
                      <td key={j} style={corrStyle(val)}>{val.toFixed(2)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <h3>Student Skillset Analyzer (All Registered Students)</h3>
        <small className="muted">Analyzes every answer submitted by each student across interviews. Click a row to inspect their 6 competencies, strengths, and growth areas.</small>
        <table>
          <thead>
            <tr>
              <th>Student</th>
              <th>Answers</th>
              <th>Skill Index</th>
              <th>Developer Archetype</th>
              <th>Top Role Fit</th>
              <th>Integrity</th>
            </tr>
          </thead>
          <tbody>
            {profiles.length === 0 && <tr><td colSpan={6} className="muted">No students registered yet.</td></tr>}
            {profiles.map((st) => (
              <Fragment key={st.student_id}>
                <tr className="click" onClick={() => setOpenStudent(openStudent === st.student_id ? null : st.student_id)}>
                  <td><strong>{st.name}</strong><br /><small className="muted">{st.email}</small></td>
                  <td>{st.analyzed_answers} <small className="muted">({st.sessions_count} exams)</small></td>
                  <td>{st.analyzed_answers ? <strong>{st.overall_skill_index}/100</strong> : "—"}</td>
                  <td><span className="tag open">{st.archetype?.name || "Unassessed"}</span></td>
                  <td>
                    {st.top_role ? (
                      <><span className="tag pass">{st.top_role.readiness_pct}%</span> <small>{st.top_role.role}</small></>
                    ) : "—"}
                  </td>
                  <td>
                    {st.integrity_summary?.risk_level ? (
                      <span className={"tag risk-" + st.integrity_summary.risk_level}>
                        {st.integrity_summary.avg_authenticity}% ({st.integrity_summary.risk_level})
                      </span>
                    ) : "—"}
                  </td>
                </tr>
                {openStudent === st.student_id && (
                  <tr>
                    <td colSpan={6}>
                      <p className="muted" style={{ marginTop: 0 }}>{st.summary}</p>
                      {st.competencies?.length > 0 && (
                        <div className="grid two">
                          <div className="comp-list">
                            {st.competencies.map((c) => (
                              <div key={c.key} className="comp-row">
                                <div className="row between" style={{ fontSize: ".85em" }}>
                                  <span>{c.label}</span>
                                  <strong>{c.score}/100</strong>
                                </div>
                                <div className="comp-track">
                                  <div className="comp-fill" style={{ width: `${c.score}%` }} />
                                </div>
                              </div>
                            ))}
                          </div>
                          <div>
                            <strong>Strengths</strong>
                            <ul style={{ margin: "4px 0 8px", paddingLeft: 18 }}>
                              {(st.strengths || []).length ? st.strengths.map((x, idx) => <li key={idx}>{x}</li>) : <li className="muted">Not enough answers yet</li>}
                            </ul>
                            <strong>Growth Areas</strong>
                            <ul style={{ margin: "4px 0", paddingLeft: 18 }}>
                              {(st.weaknesses || []).length ? st.weaknesses.map((x, idx) => <li key={idx}>{x}</li>) : <li className="muted">None flagged</li>}
                            </ul>
                          </div>
                        </div>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <div className="row between">
          <div>
            <h3 style={{ margin: 0 }}>Cross-Candidate AST Plagiarism &amp; Code Similarity Detector</h3>
            <small className="muted">
              Alpha-renames AST identifiers + TF-IDF n-gram cosine similarity to detect copied or renamed solutions across candidates ({plag.data?.pairs_compared || 0} pairs scanned).
            </small>
          </div>
          <span className={"tag " + ((plag.data?.flagged_count || 0) > 0 ? "fail" : "pass")}>
            {plag.data?.flagged_count || 0} Flagged Pair(s)
          </span>
        </div>
        <table>
          <thead><tr><th>Question</th><th>Candidate A</th><th>Candidate B</th><th>Similarity</th><th>Type</th></tr></thead>
          <tbody>
            {(plag.data?.flagged_pairs || []).length === 0 && (
              <tr><td colSpan={5} className="muted">No cross-candidate code clones above {plag.data?.threshold_pct || 80}% threshold.</td></tr>
            )}
            {(plag.data?.flagged_pairs || []).map((p, idx) => (
              <Fragment key={idx}>
                <tr className="click flag" onClick={() => setOpenPair(openPair === idx ? null : idx)}>
                  <td><strong>{p.question_title}</strong></td>
                  <td>{p.candidate_a.name}</td>
                  <td>{p.candidate_b.name}</td>
                  <td><span className={"tag " + (p.risk === "high" ? "fail" : "partial")}>{p.similarity_pct}%</span></td>
                  <td>{p.match_type}</td>
                </tr>
                {openPair === idx && (
                  <tr>
                    <td colSpan={5}>
                      <small className="muted">AST Sequence Match: {p.ast_sequence_pct}% · TF-IDF Cosine: {p.tfidf_cosine_pct}%</small>
                      <div className="diff-grid" style={{ marginTop: 6 }}>
                        <div><small><strong>{p.candidate_a.name}</strong></small><pre className="code">{p.candidate_a.code}</pre></div>
                        <div><small><strong>{p.candidate_b.name}</strong></small><pre className="code">{p.candidate_b.code}</pre></div>
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h3>Security &amp; RBAC Audit Log</h3>
        <small className="muted">Tracks administrative and mentor actions (settings updates, IRT calibration applies, mentor credential changes, live launches).</small>
        <table className="tight">
          <thead><tr><th>Time (UTC)</th><th>Role</th><th>Actor</th><th>Action</th><th>Target</th></tr></thead>
          <tbody>
            {(logs.data || []).length === 0 && <tr><td colSpan={5} className="muted">No audit events recorded yet.</td></tr>}
            {(logs.data || []).map((lg) => (
              <tr key={lg.id}>
                <td><small className="mono">{(lg.created_at || "").replace("T", " ").slice(0, 19)}</small></td>
                <td><span className="tag open">{lg.actor_role}</span></td>
                <td>{lg.actor_name}</td>
                <td><code>{lg.action}</code></td>
                <td className="muted">{lg.target}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
