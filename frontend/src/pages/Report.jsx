import { Fragment, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import { fireConfetti, ScoreRing, SkeletonCards, useToast } from "../components/Effects.jsx";
import { Icon } from "../components/Icons.jsx";
import { SkillBars, SkillRadar } from "../components/SkillPanel.jsx";
import SkillsetPanel from "../components/SkillsetPanel.jsx";
import { Alert, fmtDate, fmtDuration, useLoad } from "../components/ui.jsx";
import { ThemeToggle } from "../theme.jsx";

export default function Report() {
  const { id } = useParams();
  const toast = useToast();
  const { data: r, error } = useLoad(() => api.report(id), [id]);
  const [openRow, setOpenRow] = useState(null);
  const celebrated = useRef(false);

  useEffect(() => {
    if (r?.result && !celebrated.current && (r.result.grade === "A" || r.result.grade === "B")) {
      celebrated.current = true;
      fireConfetti();
    }
  }, [r]);

  if (error) return <div className="center"><Alert>{error}</Alert></div>;
  if (!r) return <div className="page report"><SkeletonCards count={3} /></div>;

  const download = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(r, null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `report-${r.session_id.slice(0, 8)}.json` });
    a.click(); URL.revokeObjectURL(url);
    toast("Downloaded full JSON report");
  };

  const copyVerify = async () => {
    const url = `${window.location.origin}/verify/${r.session_id}`;
    try { await navigator.clipboard.writeText(url); toast("Public verification link copied!"); }
    catch { toast(url, "info"); }
  };

  return (
    <div className="page report">
      <div className="row between noprint" style={{ marginBottom: 14 }}>
        <div className="row" style={{ gap: 12 }}>
          <BrandLogo compact />
          <Link to={localStorage.getItem("student_token") ? "/student" : "/"} className="small-btn button">← {localStorage.getItem("student_token") ? "My dashboard" : "Home"}</Link>
        </div>
        <span className="row" style={{ gap: 8 }}>
          <ThemeToggle compact />
          <button type="button" onClick={copyVerify}><Icon name="copy" size={14} /> Copy verify link</button>
          <Link className="button" to={`/verify/${r.session_id}`}>Public verifier</Link>
          <a className="button primary" href={api.certificatePdfUrl(r.session_id)} target="_blank" rel="noreferrer">PDF Certificate</a>
          <button onClick={() => window.print()}>Print</button>
          <button onClick={download}>JSON</button>
        </span>
      </div>

      <div className="card cert-hero">
        <div className="row between" style={{ gap: 20 }}>
          <div>
            <span className="tag pass" style={{ marginBottom: 6 }}><Icon name="shield" size={13} /> Cryptographically Signed Report</span>
            <h1 style={{ margin: "2px 0 4px" }}>{r.candidate_name}</h1>
            <p className="muted" style={{ margin: 0 }}>
              {r.result?.course_name || "Adaptive Technical Assessment"} · {fmtDate(r.started_at)} – {fmtDate(r.ended_at)}
            </p>
            {r.result && (
              <div className="ml-chips" style={{ marginTop: 10 }}>
                <span className={"tag " + r.result.grade}>Grade {r.result.grade}</span>
                <span className="tag open">Marks {r.result.marks_obtained}/{r.result.marks_total}</span>
                <span className="tag">Tests {r.result.avg_tests_passed}%</span>
                <span className="tag">⏱ {fmtDuration(r.result.duration_s)}</span>
              </div>
            )}
          </div>
          {r.result && (
            <div className="row" style={{ gap: 14 }}>
              <ScoreRing value={r.result.score} label="Score" />
              <ScoreRing value={r.result.ability_score} size={94} stroke={8} label="Ability" />
            </div>
          )}
        </div>
      </div>

      <div className="grid two">
        <div className="card"><h3>Adaptive Skills</h3><SkillBars skills={r.skills} /></div>
        <div className="card"><h3>Overview Radar</h3><SkillRadar skills={r.skills} height={260} /></div>
      </div>

      <div className="card">
        <h3>Executive Summary</h3>
        <ul>{r.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        <small className="muted">Score = marks earned, with harder questions counting more. Ability estimate and the skill bars come from the 2PL-IRT Kalman model with 95% credible intervals.</small>
      </div>

      {r.resume_comparison && (
        <div className="card">
          <div className="row between">
            <div>
              <h3 style={{ margin: 0 }}>Resume vs. Verified Interview Skills</h3>
              <small className="muted">Compares skills extracted from your uploaded resume against your adaptive interview evidence.</small>
            </div>
            <div className="ml-chips" style={{ margin: 0 }}>
              <span className="tag pass">{r.resume_comparison.verified_matches} Verified</span>
              {r.resume_comparison.overclaimed_gaps > 0 && (
                <span className="tag fail">{r.resume_comparison.overclaimed_gaps} Gap(s)</span>
              )}
            </div>
          </div>
          <table className="tight" style={{ marginTop: 8 }}>
            <thead><tr><th>Subject</th><th>Claimed on Resume</th><th>Verified Score</th><th>Status</th></tr></thead>
            <tbody>
              {(r.resume_comparison.rows || []).map((row) => (
                <tr key={row.subject_id}>
                  <td><strong>{row.subject}</strong></td>
                  <td>{row.claimed_on_resume ? `Yes (${row.resume_signal_pct}%)` : "Not emphasized"}</td>
                  <td><strong>{row.verified_score_pct}%</strong> <small className="muted">({row.questions_asked} Q)</small></td>
                  <td>
                    <span className={"tag " + (row.status === "Verified match" || row.status === "Hidden strength" ? "pass" : row.status === "Overclaimed gap" ? "fail" : "partial")}>
                      {row.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {r.ml_analysis && <SkillsetPanel ml={r.ml_analysis} showMultivariate />}

      <div className="card">
        <h3>Answers &amp; AI Line-by-Line Code Review</h3>
        <small className="muted">Click any answer row to inspect AI refactoring suggestions and compare your solution side-by-side with the reference implementation.</small>
        <table>
          <thead><tr><th>Question</th><th>Subject</th><th>Lang</th><th>Result</th><th>Credit</th><th>Big-O / Quality</th><th>Notes</th></tr></thead>
          <tbody>
            {r.submissions.map((s, i) => (
              <Fragment key={i}>
                <tr className="click" onClick={() => setOpenRow(openRow === i ? null : i)}>
                  <td><strong>{s.question}</strong></td>
                  <td>{s.subject}</td>
                  <td><span className="tag">{s.language || "python"}</span></td>
                  <td><span className={"tag " + s.verdict}>{s.verdict}</span></td>
                  <td>{Math.round(s.graded_response * 100)}%</td>
                  <td>{s.ml_code ? <><span className="tag open">{s.ml_code.big_o}</span> <small className="muted">{s.ml_code.quality_score}/100</small></> : "—"}</td>
                  <td>{s.faults.join(", ") || "—"}</td>
                </tr>
                {openRow === i && (
                  <tr>
                    <td colSpan={7}>
                      {s.code_review && (
                        <div style={{ marginBottom: 8 }}>
                          <strong>AI Code Review:</strong> <span className="muted">{s.code_review.summary}</span>
                          {s.code_review.findings?.length > 0 && (
                            <ul style={{ margin: "4px 0 8px", paddingLeft: 18 }}>
                              {s.code_review.findings.map((f, j) => (
                                <li key={j}>
                                  <span className={"tag " + (f.severity === "high" ? "fail" : f.severity === "medium" ? "partial" : "")} style={{ marginRight: 6 }}>
                                    Line {f.line} · {f.category}
                                  </span>
                                  {f.message}
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>
                      )}
                      {s.voice_analysis?.has_voice && (
                        <div className="muted" style={{ marginBottom: 8, fontSize: ".88em" }}>
                          <strong>🎙️ Voice Explanation Score:</strong> {s.voice_analysis.communication_score}/100 · {s.voice_analysis.feedback?.join(" ")}
                        </div>
                      )}
                      <div className="diff-grid">
                        <div>
                          <small className="muted"><strong>Your Submitted Code</strong></small>
                          <pre className="code">{s.code || "(blank)"}</pre>
                        </div>
                        {s.code_review?.reference_solution && (
                          <div>
                            <small className="muted"><strong>Reference Solution</strong></small>
                            <pre className="code">{s.code_review.reference_solution}</pre>
                          </div>
                        )}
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
        <div className="row between">
          <h3 style={{ margin: 0 }}>Cryptographic Verification</h3>
          <Link to={`/verify/${r.session_id}`}>Open public verifier →</Link>
        </div>
        <p className="muted">Every answer and score update is chained with SHA-256 and the final hash is signed with Ed25519 so any recruiter can replay and verify this report.</p>
        <dl className="kv">
          <dt>Engine</dt><dd>{r.ledger.engine}</dd>
          <dt>Question bank hash</dt><dd><code>{r.ledger.bank_hash}</code></dd>
          <dt>Final chain hash</dt><dd><code>{r.ledger.head_hash}</code></dd>
          <dt>Ed25519 signature</dt><dd><code>{r.ledger.signature}</code></dd>
          <dt>Public key</dt><dd><code>{r.ledger.public_key}</code></dd>
        </dl>
      </div>
    </div>
  );
}
