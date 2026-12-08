import Editor from "@monaco-editor/react";
import { Fragment, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import LiveChatPanel from "../components/LiveChatPanel.jsx";
import ReplayPlayer from "../components/ReplayPlayer.jsx";
import { SkillBars, SkillRadar } from "../components/SkillPanel.jsx";
import SkillsetPanel from "../components/SkillsetPanel.jsx";
import TestMatrix from "../components/TestMatrix.jsx";
import { Alert, fmtDate, fmtTime, Md, useLoad } from "../components/ui.jsx";
import VideoCallPanel from "../components/VideoCallPanel.jsx";
import WhiteboardPanel from "../components/WhiteboardPanel.jsx";
import { useLiveRoom } from "../hooks/useLiveRoom.js";
import { defineMonacoThemes, useColors, useTheme } from "../theme.jsx";

export default function SessionDetail() {
  const { id } = useParams();
  const { data: d, error, reload } = useLoad(() => api.admin.get("/sessions/" + id), [id], 15000);
  const mlLoad = useLoad(() => api.admin.get(`/sessions/${id}/ml-analysis`), [id], 15000);
  const replayLoad = useLoad(() => api.admin.get(`/sessions/${id}/replay`), [id]);
  const [stageTab, setStageTab] = useState("editor"); // editor | whiteboard
  const colors = useColors();
  const theme = useTheme();
  const [ver, setVer] = useState(null);
  const [open, setOpen] = useState(null);
  const [tick, setTick] = useState(Date.now());

  const authParams = useMemo(() => ({
    admin_token: localStorage.getItem("admin_token") || "",
  }), []);

  const isActive = d?.session?.status === "active";

  const room = useLiveRoom({
    kind: "session",
    id,
    role: "interviewer",
    authParams,
    enabled: Boolean(d && isActive),
    onSessionUpdate: () => { reload(); mlLoad.reload(); },
  });

  useEffect(() => {
    if (!isActive) return undefined;
    const t = setInterval(() => setTick(Date.now()), 1000);
    return () => clearInterval(t);
  }, [isActive]);

  if (!d) return <div className="page"><Alert>{error}</Alert></div>;
  const s = d.session;

  const subjects = [...new Set(d.trajectory.map((t) => t.subject))];
  const rows = [];
  const last = {};
  d.trajectory.forEach((t) => { last[t.subject] = t.mu; rows.push({ step: t.step, ...last }); });

  const liveSnap = room.liveCode || d.live_code || {};
  const liveText = liveSnap.code ?? d.current_question?.starter_code ?? "";
  const liveRun = room.lastRun || d.last_run;
  const candidateOnline = room.otherPeers.some((p) => p.role === "candidate");
  const isTyping = isActive && room.typingAt > 0 && tick - room.typingAt < 2500;
  const chatMessages = isActive ? room.messages : (d.chat || []);
  const ml = mlLoad.data;

  return (
    <div className="page wide-page">
      <Link to="/admin/sessions">← Sessions</Link>
      <div className="row between" style={{ marginTop: 6 }}>
        <div>
          <h1 style={{ marginBottom: 4 }}>
            {s.candidate_name}{" "}
            <span className={"tag " + s.status}>{s.status}</span>{" "}
            {s.is_live_proctored && <span className="tag open">Live interview</span>}
          </h1>
          <p className="muted" style={{ margin: 0 }}>
            {s.candidate_email || "No email"} · started {fmtDate(s.started_at)}
            {s.ended_at ? " · ended " + fmtDate(s.ended_at) : " · real-time WebSocket stream"}
            {s.interviewer_name ? ` · interviewer: ${s.interviewer_name}` : ""}
          </p>
        </div>
        {isActive && (
          <div className="row" style={{ gap: 8 }}>
            <span className={"presence-pill " + (candidateOnline ? "online" : "")}>
              <span className={"dot " + (candidateOnline ? "live" : "offline")} />
              {candidateOnline ? "Candidate online" : "Candidate offline"}
            </span>
            {isTyping && <span className="tag active typing-pill">Typing live…</span>}
          </div>
        )}
      </div>

      {isActive && (
        <div className="live-stage">
          <div className="card live-code-card">
            <div className="row between" style={{ marginBottom: 8 }}>
              <div>
                <h3 style={{ margin: 0 }}>
                  Live editor{d.current_question ? `: ${d.current_question.title}` : ""}
                </h3>
                {d.current_question && (
                  <small className="muted">
                    <span className="tag" style={{ marginRight: 6 }}>{d.current_question.subject}</span>
                    Function: <code>{d.current_question.function_name}</code>
                  </small>
                )}
              </div>
              <div className="row" style={{ gap: 8 }}>
                <button type="button" className={"small-btn" + (stageTab === "editor" ? " primary" : "")} onClick={() => setStageTab("editor")}>Live Code</button>
                <button type="button" className={"small-btn" + (stageTab === "whiteboard" ? " primary" : "")} onClick={() => setStageTab("whiteboard")}>Whiteboard</button>
                {liveSnap.cursor_line != null && (
                  <small className="muted mono">Ln {liveSnap.cursor_line}, Col {liveSnap.cursor_col ?? 1}</small>
                )}
                {liveSnap.updated_at && (
                  <small className="muted">Updated {fmtTime(liveSnap.updated_at)}</small>
                )}
              </div>
            </div>

            {stageTab === "whiteboard" ? (
              <WhiteboardPanel room={room} height={350} />
            ) : (
            <>
            {d.current_question?.prompt && (
              <details className="schema" style={{ marginBottom: 8 }}>
                <summary>View current question prompt</summary>
                <div className="example"><Md text={d.current_question.prompt} /></div>
              </details>
            )}

            <div className="live-editor-box">
              <Editor
                height="360px"
                defaultLanguage="python"
                theme={theme === "dark" ? "sim-dark" : "sim-light"}
                beforeMount={defineMonacoThemes}
                value={liveText}
                options={{
                  readOnly: true,
                  domReadOnly: true,
                  minimap: { enabled: false },
                  fontSize: 13,
                  automaticLayout: true,
                  scrollBeyondLastLine: false,
                  lineNumbers: "on",
                }}
              />
            </div>

            <div className="live-run-box">
              <div className="row between">
                <strong style={{ fontSize: ".88em" }}>Latest test run (before submit)</strong>
                {liveRun?.updated_at && <small className="muted">{fmtTime(liveRun.updated_at)}</small>}
              </div>
              {!liveRun && <small className="muted">Candidate hasn't run tests on this question yet.</small>}
              {liveRun && (
                <>
                  <div style={{ marginTop: 4 }}>
                    <span className={"tag " + (liveRun.passed === liveRun.total ? "pass" : liveRun.passed > 0 ? "partial" : "fail")}>
                      {liveRun.passed}/{liveRun.total} tests passed
                    </span>
                    {liveRun.question_title && <small className="muted" style={{ marginLeft: 8 }}>{liveRun.question_title}</small>}
                  </div>
                  {liveRun.fatal && <pre className="detail">{liveRun.fatal}</pre>}
                  <TestMatrix tests={liveRun.tests || []} />
                  {liveRun.stdout && <pre className="stdout">{liveRun.stdout}</pre>}
                </>
              )}
            </div>
            </>
            )}
          </div>

          <div className="live-comm-col">
            <div className="card" style={{ margin: 0 }}>
              <VideoCallPanel room={room} selfLabel={s.interviewer_name || "Interviewer"} compact />
            </div>
            <div className="card live-chat-card" style={{ margin: 0 }}>
              <div className="row between" style={{ marginBottom: 6 }}>
                <h3 style={{ margin: 0 }}>Live chat</h3>
                <small className="muted">{room.connected ? "Connected" : "Reconnecting…"}</small>
              </div>
              <LiveChatPanel
                messages={chatMessages}
                onSend={room.sendChat}
                selfRole="interviewer"
                disabled={!room.connected}
                placeholder="Send a hint or question to the candidate…"
              />
            </div>
          </div>
        </div>
      )}

      {ml?.copilot && (
        <div className="card">
          <div className="row between" style={{ marginBottom: 6 }}>
            <h3 style={{ margin: 0 }}>AI Interviewer Co-Pilot &amp; Live Signals</h3>
            <div className="ml-chips" style={{ margin: 0 }}>
              {ml.live_code_ml && ml.live_code_ml.big_o !== "N/A" && (
                <>
                  <span className="tag open">Live Draft: {ml.live_code_ml.big_o}</span>
                  <span className="tag">Draft Quality: {ml.live_code_ml.quality_score}/100</span>
                  <span className="tag">{ml.live_code_ml.approach_family}</span>
                </>
              )}
              {ml.integrity_summary && (
                <span className={"tag risk-" + (ml.integrity_summary.risk_level || "low")}>
                  Integrity: {ml.integrity_summary.avg_authenticity}% ({ml.integrity_summary.risk_level} risk)
                </span>
              )}
            </div>
          </div>
          <small className="muted">Suggested follow-up probes generated from the candidate's live draft, past faults, and telemetry:</small>
          <ul className="copilot-list">
            {(ml.copilot.suggested_followups || []).map((p, idx) => (
              <li key={idx}><strong>{p.category}:</strong> {p.prompt}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid two">
        <div className="card"><h3>Current skill estimate</h3><SkillBars skills={d.beliefs} /></div>
        <div className="card"><h3>Profile</h3><SkillRadar skills={d.beliefs} /></div>
      </div>

      {ml && <SkillsetPanel ml={ml} showIntegrity showMultivariate title="AI Student Skillset & Role-Readiness Analysis" />}

      <div className="card">
        <h3>Ability estimate (μ) after each update</h3>
        <ResponsiveContainer width="100%" height={240}>
          <LineChart data={rows}><CartesianGrid strokeDasharray="3 3" stroke={colors.grid} /><XAxis dataKey="step" stroke={colors.muted} /><YAxis stroke={colors.muted} /><Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--grid)", color: "var(--text)" }} /><Legend />
            {subjects.map((n, i) => <Line key={n} type="monotone" dataKey={n} stroke={colors.series[i % colors.series.length]} dot={false} connectNulls isAnimationActive={false} />)}
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="card">
        <div className="row between">
          <h3 style={{ margin: 0 }}>Code Playback Timeline (Session Replay DVR)</h3>
          <button className="small-btn" onClick={replayLoad.reload}>Refresh frames</button>
        </div>
        <small className="muted">Scrub or replay timestamped editor snapshots, test runs, and submissions to observe the candidate's problem-solving journey.</small>
        <div style={{ marginTop: 10 }}>
          <ReplayPlayer replay={replayLoad.data} />
        </div>
      </div>

      <div className="card">
        <h3>Submissions</h3>
        <table>
          <thead><tr><th>#</th><th>Question</th><th>Subject</th><th>Verdict</th><th>T / A / E</th><th>r</th><th>ω</th><th>Big-O / Quality</th><th>Faults</th><th>ML Integrity</th></tr></thead>
          <tbody>
            {d.submissions.length === 0 && <tr><td colSpan={10} className="muted">No submissions yet.</td></tr>}
            {d.submissions.map((x, i) => (
              <Fragment key={x.id}>
                <tr onClick={() => setOpen(open === x.id ? null : x.id)} className="click">
                  <td>{i + 1}</td><td>{x.question}</td><td>{x.subject}</td><td><span className={"tag " + x.verdict}>{x.verdict}</span></td>
                  <td>{[x.T, x.A, x.E].map((v) => (v ?? 0).toFixed(2)).join(" / ")}</td><td>{x.r.toFixed(2)}</td><td>{x.omega.toFixed(2)}</td>
                  <td>{x.ml_code ? <><span className="tag open">{x.ml_code.big_o}</span> <small className="muted">{x.ml_code.quality_score}</small></> : "—"}</td>
                  <td>{x.faults.join(", ") || "—"}</td>
                  <td>
                    {x.ml_integrity ? (
                      <span className={"tag risk-" + x.ml_integrity.risk_level}>
                        {x.ml_integrity.authenticity_score}% ({x.ml_integrity.risk_level})
                      </span>
                    ) : (x.telemetry.telemetry_flagged ? "⚠ paste flagged" : `${x.telemetry.edit_count ?? 0} edits`)}
                  </td>
                </tr>
                {open === x.id && (
                  <tr>
                    <td colSpan={10}>
                      {x.ml_integrity?.reasons?.length > 0 && (
                        <div className="muted" style={{ marginBottom: 6, fontSize: ".86em" }}>
                          <strong>Integrity notes:</strong> {x.ml_integrity.reasons.join(" · ")}
                        </div>
                      )}
                      {x.ml_code && (
                        <div className="muted" style={{ marginBottom: 6, fontSize: ".86em" }}>
                          <strong>ML Code Analysis:</strong> {x.ml_code.big_o} (conf {Math.round((x.ml_code.big_o_confidence || 0) * 100)}%) · {x.ml_code.approach_family} · Quality {x.ml_code.quality_score}/100
                        </div>
                      )}
                      <pre className="code">{x.code || "(blank)"}</pre>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      {!isActive && chatMessages.length > 0 && (
        <div className="card">
          <h3>Interview chat transcript ({chatMessages.length})</h3>
          <div className="chat-transcript">
            {chatMessages.map((m) => (
              <div key={m.id} className="chat-msg">
                <div className="chat-meta">
                  <strong>{m.sender_name}</strong>
                  <span className={"tag " + (m.sender_role === "interviewer" ? "open" : "pass")}>{m.sender_role}</span>
                  <small className="muted">{fmtDate(m.created_at)}</small>
                </div>
                <div className="chat-bubble">{m.text}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        <div className="row between">
          <h3>Tamper-evident ledger ({d.events.length} events)</h3>
          <button className="primary" onClick={async () => setVer(await api.admin.post(`/sessions/${id}/verify`))}>Verify ledger</button>
        </div>
        {ver && (
          <div className={"alert " + (ver.ok ? "ok" : "error")}>
            <strong>{ver.ok ? "Verified ✓" : "Verification failed ✗"}</strong>
            <ul>{ver.checks.map((c) => <li key={c.name}>{c.ok ? "✓" : "✗"} {c.name} {c.detail}</li>)}</ul>
          </div>
        )}
        <dl className="kv"><dt>Bank hash</dt><dd><code>{s.bank_hash}</code></dd><dt>Head hash</dt><dd><code>{s.head_hash || "(session still active)"}</code></dd></dl>
        <table className="tight">
          <thead><tr><th>Seq</th><th>Type</th><th>Hash</th><th>Detail</th></tr></thead>
          <tbody>
            {d.events.map((e) => (
              <tr key={e.seq}><td>{e.seq}</td><td>{e.type}</td><td><code>{e.hash.slice(0, 12)}…</code></td>
                <td className="muted">{e.type === "selection" ? e.payload.text : e.type === "submission" ? `r=${e.payload.r.toFixed(3)} ω=${e.payload.omega}` : ""}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
