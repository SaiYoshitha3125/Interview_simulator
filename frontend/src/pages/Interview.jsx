import Editor from "@monaco-editor/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import { ConfirmModal, fireConfetti, isSoundEnabled, playChime, setSoundEnabled, useToast } from "../components/Effects.jsx";
import { Icon } from "../components/Icons.jsx";
import LiveChatPanel from "../components/LiveChatPanel.jsx";
import { SkillBars, SkillRadar } from "../components/SkillPanel.jsx";
import TestMatrix from "../components/TestMatrix.jsx";
import { Alert, Md, parseUtc } from "../components/ui.jsx";
import VideoCallPanel from "../components/VideoCallPanel.jsx";
import WhiteboardPanel from "../components/WhiteboardPanel.jsx";
import { useLiveRoom } from "../hooks/useLiveRoom.js";
import { defineMonacoThemes, ThemeToggle, useTheme } from "../theme.jsx";

const LANG_STARTER = (q, lang) => {
  if (!q || lang === "python") return q?.starter_code || "";
  const fn = q.function_name || "solve";
  const m = (q.starter_code || "").match(/def\s+\w+\(([^)]*)\)/);
  const args = (m ? m[1] : "input").split(",").map((s) => s.trim()).filter(Boolean).join(", ");
  if (lang === "javascript") return `function ${fn}(${args}) {\n  // Write your JavaScript solution here\n  return null;\n}\n`;
  if (lang === "cpp") return `#include <bits/stdc++.h>\nusing namespace std;\n\n// Implement ${fn}(${args})\nint main() {\n    return 0;\n}\n`;
  if (lang === "java") return `import java.util.*;\n\npublic class Main {\n    // Implement ${fn}(${args})\n    public static void main(String[] args) {\n    }\n}\n`;
  return q.starter_code || "";
};

const FAULTS = {
  off_by_one_or_edge_case: "Your approach looks right, but edge cases (empty input, single item, boundaries) failed.",
  wrong_approach: "The approach may not suit this problem. Reconsider the data structure or technique.",
  correct_but_inefficient: "Correct answers, but the solution is slower than expected. Look for a faster method.",
  time_limit: "A test ran out of time. Check for repeated work or an infinite loop.",
  incomplete: "The code did not run. Check the syntax.",
  blank: "Nothing was submitted for this question.",
};

const fresh = () => ({
  start: Date.now(), last: Date.now(), firstEdit: null, maxPause: 0, pauseSum: 0,
  edits: 0, backspaces: 0, burstMax: 0, paste: 0, pasteEvents: 0, blur: 0, runs: 0,
  fsExits: 0, visSwitches: 0, voiceStart: 0, voiceDur: 0,
});
const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

export default function Interview() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const [state, setState] = useState(null);
  const [code, setCode] = useState("");
  const [language, setLanguage] = useState("python");
  const [voiceText, setVoiceText] = useState("");
  const [recording, setRecording] = useState(false);
  const [inFullscreen, setInFullscreen] = useState(!!document.fullscreenElement);
  const [proctorWarn, setProctorWarn] = useState("");
  const [out, setOut] = useState(null);
  const [review, setReview] = useState(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [showKeys, setShowKeys] = useState(false);
  const [zen, setZen] = useState(false);
  const [soundOn, setSoundOn] = useState(isSoundEnabled());
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [now, setNow] = useState(Date.now());
  const [rightTab, setRightTab] = useState("skills"); // "live" | "board" | "skills"
  const [seenMsgs, setSeenMsgs] = useState(0);
  const theme = useTheme();
  const tel = useRef(fresh());
  const recogRef = useRef(null);
  const startedAt = useRef(Date.now());
  const editorRef = useRef(null);
  const cursorRef = useRef({ lineNumber: 1, column: 1 });
  const codeRef = useRef("");
  const qIdRef = useRef(null);
  const tabInitRef = useRef(false);
  const prevMsgCount = useRef(0);

  const authParams = useMemo(() => ({
    token: localStorage.getItem("st_" + id) || "",
    student_token: localStorage.getItem("student_token") || "",
  }), [id]);

  const room = useLiveRoom({
    kind: "session", id, role: "candidate", authParams, enabled: Boolean(state),
  });

  const load = useCallback(async () => {
    try {
      const s = await api.state(id);
      if (s.status === "completed") return nav("/report/" + id, { replace: true });
      setState(s);
      const initialCode = s.question.starter_code;
      setCode(initialCode);
      codeRef.current = initialCode;
      qIdRef.current = s.question.id;
      setOut(null);
      tel.current = fresh();
      startedAt.current = parseUtc(s.started_at).getTime();
      if (!tabInitRef.current) {
        tabInitRef.current = true;
        if (s.is_live_proctored || !s.show_skills) setRightTab("live");
      }
    } catch (e) { setErr(e.status === 404 ? "This interview session was not found on this device." : e.message); }
  }, [id, nav]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  useEffect(() => {
    const syncSound = () => setSoundOn(isSoundEnabled());
    window.addEventListener("sound-change", syncSound);
    return () => window.removeEventListener("sound-change", syncSound);
  }, []);

  // Gentle chime on incoming interviewer chat message
  useEffect(() => {
    if (room.messages.length > prevMsgCount.current) {
      const last = room.messages[room.messages.length - 1];
      if (prevMsgCount.current > 0 && last?.sender_role !== "candidate") playChime("chat");
    }
    prevMsgCount.current = room.messages.length;
  }, [room.messages]);

  // Browser proctoring listeners
  useEffect(() => {
    const onVis = () => {
      if (document.hidden) {
        tel.current.visSwitches += 1;
        setProctorWarn(`Tab switch logged (${tel.current.visSwitches}x). Stay on the interview tab.`);
      }
    };
    const onFs = () => {
      const active = !!document.fullscreenElement;
      setInFullscreen(active);
      if (!active && state?.proctoring?.fullscreen) {
        tel.current.fsExits += 1;
        setProctorWarn(`Exited fullscreen (${tel.current.fsExits}x). Please re-enter fullscreen mode.`);
      }
    };
    document.addEventListener("visibilitychange", onVis);
    document.addEventListener("fullscreenchange", onFs);
    return () => {
      document.removeEventListener("visibilitychange", onVis);
      document.removeEventListener("fullscreenchange", onFs);
    };
  }, [state?.proctoring?.fullscreen]);

  // Push initial code snapshot once WebSocket connects
  useEffect(() => {
    if (room.connected && qIdRef.current) {
      room.sendCode({
        question_id: qIdRef.current, code: codeRef.current,
        cursor_line: cursorRef.current.lineNumber, cursor_col: cursorRef.current.column,
      }, true);
    }
  }, [room.connected, room.sendCode]);

  useEffect(() => {
    if (rightTab === "live") setSeenMsgs(room.messages.length);
  }, [rightTab, room.messages.length]);

  const unread = rightTab === "live" ? 0 : Math.max(0, room.messages.length - seenMsgs);
  const interviewers = room.otherPeers.filter((p) => p.role === "interviewer");

  const run = useCallback(async () => {
    if (!state || busy || review) return;
    setBusy("run"); setErr(""); tel.current.runs += 1;
    try {
      const r = await api.run(id, { question_id: state.question.id, code: codeRef.current, language });
      setOut(r);
      if (r.total > 0 && r.passed === r.total) {
        playChime("pass");
        toast(`All ${r.total} visible tests passed!`);
      }
    } catch (e) { setErr(e.message); } finally { setBusy(""); }
  }, [busy, id, language, review, state, toast]);

  const doSubmit = useCallback(async () => {
    if (!state) return;
    setConfirmOpen(false);
    if (recording && recogRef.current) { try { recogRef.current.stop(); } catch { /* ignore */ } setRecording(false); }
    setBusy("submit"); setErr("");
    const t = tel.current;
    const vDur = t.voiceDur + (t.voiceStart ? (Date.now() - t.voiceStart) / 1000 : 0);
    try {
      const r = await api.submit(id, {
        question_id: state.question.id, code: codeRef.current, language,
        telemetry: {
          duration_s: (Date.now() - t.start) / 1000, pause_ms_max: t.maxPause, edit_count: t.edits, paste_chars: t.paste,
          paste_events: t.pasteEvents, focus_losses: t.blur, runs_before_submit: t.runs,
          backspace_count: t.backspaces, time_to_first_edit_s: t.firstEdit ?? 0,
          avg_pause_ms: t.edits > 0 ? t.pauseSum / t.edits : 0, burst_chars_max: t.burstMax,
          fullscreen_exits: t.fsExits, visibility_switches: t.visSwitches,
          voice_transcript: voiceText.trim(), voice_duration_s: Math.round(vDur),
        },
      });
      setReview(r);
      if (r.result.verdict === "pass") {
        fireConfetti();
        playChime(r.finished ? "complete" : "pass");
      }
    } catch (e) { setErr(e.message); } finally { setBusy(""); }
  }, [id, language, recording, state, voiceText]);

  // Global IDE keyboard shortcuts (Ctrl+Enter run, Ctrl+Shift+Enter submit, Esc exit zen/modals)
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        if (e.shiftKey) { if (!busy && !review) setConfirmOpen(true); }
        else run();
      } else if (e.key === "Escape") {
        if (confirmOpen) setConfirmOpen(false);
        else if (showKeys) setShowKeys(false);
        else if (zen) setZen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, confirmOpen, review, run, showKeys, zen]);

  function toggleVoice() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      toast("Speech API unavailable in this browser — type your explanation below.", "info");
      setVoiceText((v) => v || " ");
      return;
    }
    if (recording && recogRef.current) {
      recogRef.current.stop();
      setRecording(false);
      if (tel.current.voiceStart) {
        tel.current.voiceDur += (Date.now() - tel.current.voiceStart) / 1000;
        tel.current.voiceStart = 0;
      }
      return;
    }
    const r = new SR();
    r.continuous = true;
    r.interimResults = false;
    r.lang = "en-US";
    r.onresult = (ev) => {
      let added = "";
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        if (ev.results[i].isFinal) added += " " + ev.results[i][0].transcript;
      }
      if (added.trim()) setVoiceText((prev) => (prev.trim() ? prev.trim() + " " + added.trim() : added.trim()));
    };
    r.onend = () => setRecording(false);
    r.onerror = () => setRecording(false);
    recogRef.current = r;
    tel.current.voiceStart = Date.now();
    setRecording(true);
    r.start();
  }

  function changeLanguage(nextLang) {
    setLanguage(nextLang);
    const tpl = LANG_STARTER(state?.question, nextLang);
    setCode(tpl);
    codeRef.current = tpl;
    setOut(null);
    toast(`Switched editor to ${nextLang.toUpperCase()}`, "info");
  }

  function onMount(editor) {
    editorRef.current = editor;
    editor.onDidChangeModelContent((ev) => {
      const n = Date.now(), t = tel.current;
      if (t.firstEdit === null) t.firstEdit = (n - t.start) / 1000;
      const pause = n - t.last;
      t.maxPause = Math.max(t.maxPause, pause);
      t.pauseSum += pause;
      t.last = n;
      t.edits += 1;
      for (const ch of ev.changes || []) {
        if (ch.rangeLength > 0 && (!ch.text || ch.text.length === 0)) t.backspaces += 1;
        if (ch.text && ch.text.length > t.burstMax) t.burstMax = ch.text.length;
      }
    });
    editor.onDidChangeCursorPosition((e) => {
      cursorRef.current = e.position;
      if (qIdRef.current) {
        room.sendCode({ question_id: qIdRef.current, code: codeRef.current, cursor_line: e.position.lineNumber, cursor_col: e.position.column });
      }
    });
    editor.onDidPaste((e) => {
      if (state?.proctoring?.disable_paste) setProctorWarn("Paste is flagged by exam proctoring settings.");
      tel.current.paste += editor.getModel().getValueInRange(e.range).length;
      tel.current.pasteEvents += 1;
    });
    editor.onDidBlurEditorText(() => { tel.current.blur += 1; });
  }

  function handleCodeChange(val) {
    const nextCode = val ?? "";
    setCode(nextCode);
    codeRef.current = nextCode;
    const pos = editorRef.current?.getPosition() || cursorRef.current;
    if (qIdRef.current) {
      room.sendCode({ question_id: qIdRef.current, code: nextCode, cursor_line: pos.lineNumber, cursor_col: pos.column });
    }
  }

  function next() {
    if (review.finished) return nav("/report/" + id);
    const nextQ = review.next_question;
    const prevLvl = state?.question?.difficulty_level || 3;
    const nextLvl = nextQ?.difficulty_level || 3;
    if (nextLvl > prevLvl) toast(`Adaptive step up → ${nextQ.difficulty_tier}`, "info");
    else if (nextLvl < prevLvl) toast(`Adaptive step calibrated → ${nextQ.difficulty_tier}`, "info");

    setState((s) => ({ ...s, question: nextQ, beliefs: review.beliefs ?? s.beliefs, answered: s.answered + 1, rationale: review.rationale }));
    setLanguage("python");
    setVoiceText("");
    setProctorWarn("");
    setCode(nextQ.starter_code);
    codeRef.current = nextQ.starter_code;
    qIdRef.current = nextQ.id;
    cursorRef.current = { lineNumber: 1, column: 1 };
    room.sendCode({ question_id: nextQ.id, code: nextQ.starter_code, cursor_line: 1, cursor_col: 1 }, true);
    setOut(null); setReview(null); tel.current = fresh();
  }

  if (err && !state) return <div className="center"><Alert>{err}</Alert></div>;
  if (!state) return <div className="center muted">Loading your interview studio…</div>;
  const q = state.question;
  const elapsed = Math.max(0, Math.floor((now - startedAt.current) / 1000));
  const failed = review?.result.tests.filter((t) => !t.passed).length ?? 0;
  const diffLevel = q.difficulty_level || 3;

  return (
    <div className={"interview" + (zen ? " zen" : "")}>
      <header className="bar">
        <BrandLogo compact />
        <span className="muted" aria-hidden="true">/</span>
        <strong>{state.course || state.title}</strong>
        {state.is_live_proctored && <span className="tag active">Live proctored</span>}
        <span className="muted" style={{ fontSize: ".88em" }}>Q{state.answered + 1}/{state.n_max}</span>
        <span className="progress"><i style={{ width: `${(state.answered / state.n_max) * 100}%` }} /></span>

        <div className="diff-meter" title="Adaptive question difficulty tier">
          <span>{q.difficulty_tier || "Core"}</span>
          <span className="diff-bars">
            {[1, 2, 3, 4, 5].map((lvl) => <i key={lvl} className={lvl <= diffLevel ? "on" : ""} />)}
          </span>
        </div>

        {interviewers.length > 0 && (
          <button
            type="button"
            className="presence-pill online"
            onClick={() => { setZen(false); setRightTab("live"); }}
            title="Interviewer is watching live — click to open call & chat"
          >
            <span className="dot live" /> {interviewers[0].name} watching
            {room.remoteInCall.length > 0 && !room.inCall ? " · In call" : ""}
          </button>
        )}

        <span className="timer">⏱ {mmss(elapsed)}</span>
        <button type="button" className={"small-btn" + (zen ? " primary" : " ghost")} onClick={() => setZen((z) => !z)} title="Toggle Zen Focus Mode (Esc to exit)">
          <Icon name="zen" size={14} /> {zen ? "Exit Zen" : "Zen"}
        </button>
        <button
          type="button"
          className="ghost small-btn"
          onClick={() => { const n = !soundOn; setSoundEnabled(n); setSoundOn(n); }}
          title={soundOn ? "Mute sound cues" : "Enable sound cues"}
        >
          <Icon name={soundOn ? "sound-on" : "sound-off"} size={15} />
        </button>
        <button type="button" className="ghost small-btn" onClick={() => setShowKeys(true)} title="Keyboard shortcuts">
          <Icon name="keyboard" size={15} />
        </button>
        <ThemeToggle />
      </header>

      <aside className="pane left">
        <div className="row between" style={{ marginBottom: 6 }}>
          <span className="tag open">{q.subject}</span>
          <small className="muted">{q.n_tests} tests (incl. hidden)</small>
        </div>
        <h2>{q.title}</h2>
        <Md text={q.prompt} />
        {q.examples?.length > 0 && (
          <>
            <h4>Examples</h4>
            {q.examples.map((e, i) => (
              <pre key={i} className="example">{`${q.function_name}(${e.args.map((a) => JSON.stringify(a)).join(", ")}) → ${JSON.stringify(e.expected)}`}</pre>
            ))}
          </>
        )}
        {q.schema && (
          <details className="schema" open>
            <summary>Database schema and sample data</summary>
            <pre className="example">{q.schema}</pre>
          </details>
        )}
      </aside>

      <main className="pane center-pane">
        {(state.proctoring?.fullscreen || proctorWarn) && (
          <div className="proctor-bar">
            <span>🛡️ Proctoring active {proctorWarn ? `· ${proctorWarn}` : ""}</span>
            {state.proctoring?.fullscreen && !inFullscreen && (
              <button type="button" className="small-btn primary" onClick={() => document.documentElement.requestFullscreen?.().catch(() => {})}>
                Enter Fullscreen
              </button>
            )}
          </div>
        )}
        <div className="editor">
          <Editor
            height="100%"
            language={language === "cpp" ? "cpp" : language}
            theme={theme === "dark" ? "sim-dark" : "sim-light"}
            beforeMount={defineMonacoThemes}
            value={code}
            onChange={handleCodeChange}
            onMount={onMount}
            options={{ minimap: { enabled: false }, fontSize: 14, fontFamily: "JetBrains Mono, monospace", automaticLayout: true, scrollBeyondLastLine: false, tabSize: 4 }}
          />
        </div>
        <div className="actions">
          <div className="lang-pills" title={q.schema ? "SQL questions run in Python SQLite" : "Switch coding language"}>
            {[["python", "Python"], ["javascript", "JS"], ["cpp", "C++"], ["java", "Java"]].map(([k, lbl]) => (
              <button key={k} type="button" disabled={!!q.schema && k !== "python"} className={language === k ? "on" : ""} onClick={() => changeLanguage(k)}>
                {lbl}
              </button>
            ))}
          </div>
          <button onClick={run} disabled={!!busy || !!review} title="Run visible tests (Ctrl+Enter)">
            {busy === "run" ? "Running…" : "▶ Run"} <kbd>Ctrl↵</kbd>
          </button>
          <button className="primary" onClick={() => setConfirmOpen(true)} disabled={!!busy || !!review} title="Submit answer (Ctrl+Shift+Enter)">
            {busy === "submit" ? "Submitting…" : "Submit answer"}
          </button>
          <button type="button" className={"small-btn" + (recording ? " muted-btn" : "")} onClick={toggleVoice} title="Record verbal explanation for Voice Communication ML">
            {recording ? <><span className="voice-eq"><i /><i /><i /></span> Stop voice</> : "🎙️ Explain"}
          </button>
          <small className="muted" style={{ marginLeft: "auto" }}>
            {room.connected ? (interviewers.length > 0 ? "● Live sync" : "● Connected") : "Connecting…"}
          </small>
          <Alert>{err}</Alert>
        </div>
        {(recording || voiceText) && (
          <div className="voice-bar">
            <small className="muted"><strong>🎙️ Verbal Explanation (scored by Communication ML):</strong></small>
            <input
              value={voiceText}
              onChange={(e) => setVoiceText(e.target.value)}
              placeholder="Explain your approach, time/space Big-O, and edge cases…"
              style={{ marginTop: 4, fontSize: ".88em" }}
            />
          </div>
        )}
        <div className="terminal">
          {!out && <span className="muted">Press <kbd>Ctrl + Enter</kbd> or click <strong>▶ Run</strong> to test your code and preview predicted Big-O complexity.</span>}
          {out && (
            <>
              <div className="row between">
                <strong>{out.passed}/{out.total} tests passed</strong>
                {out.ml_code && (
                  <div className="ml-chips" style={{ margin: 0 }}>
                    <span className="tag open">Est. Time: {out.ml_code.big_o}</span>
                    <span className="tag">Quality: {out.ml_code.quality_score}/100</span>
                    {out.ml_code.approach_family && <span className="tag">{out.ml_code.approach_family}</span>}
                  </div>
                )}
              </div>
              {out.fatal && <pre className="detail">{out.fatal}</pre>}
              <TestMatrix tests={out.tests} />
              {out.stdout && <pre className="stdout">{out.stdout}</pre>}
            </>
          )}
        </div>
      </main>

      <aside className="pane right live-side">
        <div className="tabs right-tabs">
          <button type="button" className={rightTab === "live" ? "on" : ""} onClick={() => setRightTab("live")}>
            Call &amp; chat
            {room.inCall && <span className="dot live" style={{ marginLeft: 6 }} />}
            {unread > 0 && <span className="badge-count">{unread}</span>}
          </button>
          <button type="button" className={rightTab === "board" ? "on" : ""} onClick={() => setRightTab("board")}>
            Whiteboard
          </button>
          <button type="button" className={rightTab === "skills" ? "on" : ""} onClick={() => setRightTab("skills")}>
            Skills
          </button>
        </div>

        <div style={{ display: rightTab === "live" ? "flex" : "none" }} className="live-side-body">
          <VideoCallPanel room={room} selfLabel={state.candidate_name || "You"} compact />
          <div className="chat-section">
            <div className="row between" style={{ marginBottom: 6 }}>
              <strong style={{ fontSize: ".9em" }}>Interview chat</strong>
              <small className="muted">{interviewers.length > 0 ? `${interviewers[0].name} online` : "Interviewer offline"}</small>
            </div>
            <LiveChatPanel
              messages={room.messages}
              onSend={room.sendChat}
              selfRole="candidate"
              disabled={!room.connected}
              placeholder="Message your interviewer…"
            />
          </div>
        </div>

        {rightTab === "board" && (
          <div className="skills-side-body">
            <WhiteboardPanel room={room} height={280} />
          </div>
        )}

        {rightTab === "skills" && (
          <div className="skills-side-body">
            {room.inCall && (
              <div className="alert ok" style={{ marginTop: 0, padding: "6px 10px", fontSize: ".85em" }}>
                Call is active. <button type="button" className="ghost small-btn" onClick={() => setRightTab("live")}>Return to call</button>
              </div>
            )}
            {state.show_skills ? (
              <>
                <h3>Your live skill profile</h3>
                <SkillBars skills={state.beliefs} />
                <SkillRadar skills={state.beliefs} />
                <small className="muted">Updated after every answer. Wider ranges mean less evidence so far.</small>
              </>
            ) : <p className="muted">Your results will be shown when the interview finishes.</p>}
            {state.rationale && <div className="why"><strong>Why this question?</strong><p>{state.rationale}</p></div>}
          </div>
        )}
      </aside>

      <ConfirmModal
        open={confirmOpen}
        title="Submit this solution?"
        message="Your code will be graded against all public and hidden test cases, analyzed by our Big-O & Code Quality ML models, and locked into the tamper-evident ledger."
        confirmLabel="Submit answer →"
        onConfirm={doSubmit}
        onCancel={() => setConfirmOpen(false)}
      />

      {showKeys && (
        <div className="modal-back" onClick={() => setShowKeys(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()} style={{ width: "min(400px, 100%)" }}>
            <h3 style={{ marginTop: 0 }}>IDE Keyboard Shortcuts</h3>
            <dl className="kv" style={{ gridTemplateColumns: "150px 1fr" }}>
              <dt><kbd>Ctrl</kbd> + <kbd>Enter</kbd></dt><dd>Run visible tests &amp; preview Big-O</dd>
              <dt><kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Enter</kbd></dt><dd>Open Submit confirmation</dd>
              <dt><kbd>Esc</kbd></dt><dd>Exit Zen Focus Mode / close dialogs</dd>
            </dl>
            <div className="row end"><button className="primary" onClick={() => setShowKeys(false)}>Got it</button></div>
          </div>
        </div>
      )}

      {review && (
        <div className="modal-back">
          <div className="modal">
            <h3>{review.result.verdict === "pass" ? "All tests passed 🎉" : review.result.verdict === "partial" ? "Partly correct" : "Not quite"}</h3>
            <p>{review.result.tests.length - failed} of {review.result.tests.length} tests passed.</p>
            {review.result.ml_code && (
              <div className="ml-chips">
                <span className="tag open">Predicted Big-O: {review.result.ml_code.big_o}</span>
                <span className="tag pass">Code Quality: {review.result.ml_code.quality_score}/100</span>
                {review.result.ml_code.approach_family && <span className="tag">{review.result.ml_code.approach_family}</span>}
                {review.result.voice_analysis?.has_voice && (
                  <span className="tag pass">🎙️ Communication: {review.result.voice_analysis.communication_score}/100</span>
                )}
              </div>
            )}
            {review.result.faults.map((f) => <p key={f} className="hint">💡 {FAULTS[f] || f}</p>)}
            {review.result.fatal && <pre className="detail">{review.result.fatal}</pre>}
            <TestMatrix tests={review.result.tests} />
            {review.rationale && !review.finished && <p className="muted">{review.rationale}</p>}
            {review.finished && <p><strong>Interview complete</strong> ({review.finish_reason}).</p>}
            <button className="primary" onClick={next}>{review.finished ? "View my report →" : "Next adaptive question →"}</button>
          </div>
        </div>
      )}
    </div>
  );
}
