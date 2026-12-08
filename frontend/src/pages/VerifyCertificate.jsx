import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { ScoreRing, SkeletonCards, useToast } from "../components/Effects.jsx";
import { Icon } from "../components/Icons.jsx";
import { SkillBars } from "../components/SkillPanel.jsx";
import { Alert, fmtDate, useLoad } from "../components/ui.jsx";
import { ThemeToggle } from "../theme.jsx";

export default function VerifyCertificate() {
  const { id } = useParams();
  const toast = useToast();
  const { data: v, error } = useLoad(() => api.publicVerify(id), [id]);

  if (error) return <div className="center"><Alert>{error}</Alert></div>;
  if (!v) return <div className="page report"><SkeletonCards count={3} /></div>;

  const copyLink = async () => {
    try { await navigator.clipboard.writeText(window.location.href); toast("Verification link copied!"); }
    catch { toast(window.location.href, "info"); }
  };

  return (
    <div className="page report">
      <div className="row between" style={{ marginBottom: 14 }}>
        <Link to="/" className="brand-logo"><span className="brand-mark-box" style={{ width: 28, height: 28, fontSize: ".82rem" }}>IS</span><span>Interview Studio</span></Link>
        <div className="row" style={{ gap: 8 }}>
          <ThemeToggle />
          <button type="button" onClick={copyLink}><Icon name="copy" size={14} /> Copy link</button>
          <a className="button primary" href={api.certificatePdfUrl(id)} target="_blank" rel="noreferrer">
            Download PDF Certificate
          </a>
        </div>
      </div>

      <div className={"alert " + (v.verified ? "ok" : "error")}>
        <strong>{v.verified ? "✓ Cryptographically Verified Credential (Ed25519 + SHA-256 Chain Intact)" : "✗ Cryptographic Verification Failed"}</strong>
        <div style={{ marginTop: 4, fontSize: ".88em" }}>
          All {v.checks?.length || 0} audit checks replayed deterministically against the immutable ledger.
        </div>
      </div>

      <div className="card cert-hero">
        <div className="row between" style={{ gap: 18 }}>
          <div>
            <span className="tag open" style={{ marginBottom: 6 }}>Verified Engineering Credential</span>
            <h1 style={{ margin: "2px 0 4px" }}>{v.candidate_name}</h1>
            <p className="muted" style={{ margin: 0 }}>
              {v.course_name || "Adaptive Technical Assessment"} · Completed {fmtDate(v.ended_at)}
            </p>
            <div className="ml-chips" style={{ marginTop: 10 }}>
              <span className={"tag " + v.grade}>Grade {v.grade}</span>
              {v.archetype?.name && <span className="tag open">{v.archetype.name}</span>}
              {v.top_role && <span className="tag pass">{v.top_role.role}: {v.top_role.readiness_pct}%</span>}
            </div>
          </div>
          <div className="row" style={{ gap: 12 }}>
            <ScoreRing value={v.score} label="Score" />
            <ScoreRing value={v.overall_skill_index} size={92} stroke={8} label="Skill Idx" />
          </div>
        </div>
      </div>

      <div className="grid two">
        <div className="card">
          <h3>Verified Subject Skills</h3>
          <SkillBars skills={v.skills || []} />
        </div>
        <div className="card">
          <h3>AI 6-Dimension Competencies</h3>
          <div className="comp-list">
            {(v.competencies || []).map((c) => (
              <div key={c.key} className="comp-row">
                <div className="row between" style={{ fontSize: ".86em" }}><span>{c.label}</span><strong>{c.score}/100</strong></div>
                <div className="comp-track"><div className="comp-fill" style={{ width: `${c.score}%` }} /></div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card">
        <h3>Cryptographic Proof &amp; Audit Replay</h3>
        <ul>
          {(v.checks || []).map((c) => (
            <li key={c.name}>{c.ok ? "✓" : "✗"} <strong>{c.name}</strong> {c.detail}</li>
          ))}
        </ul>
        <dl className="kv">
          <dt>Session ID</dt><dd><code>{v.session_id}</code></dd>
          <dt>Bank hash</dt><dd><code>{v.bank_hash}</code></dd>
          <dt>Final chain hash</dt><dd><code>{v.head_hash}</code></dd>
          <dt>Ed25519 signature</dt><dd><code>{v.signature}</code></dd>
          <dt>Public key</dt><dd><code>{v.public_key}</code></dd>
        </dl>
      </div>
    </div>
  );
}
