import Editor from "@monaco-editor/react";
import { useEffect, useState } from "react";
import { defineMonacoThemes, useTheme } from "../theme.jsx";

export default function ReplayPlayer({ replay }) {
  const theme = useTheme();
  const frames = replay?.frames || [];
  const [idx, setIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);

  useEffect(() => {
    setIdx(0);
    setPlaying(false);
  }, [replay?.session_id]);

  useEffect(() => {
    if (!playing || frames.length <= 1) return undefined;
    const t = setInterval(() => {
      setIdx((cur) => {
        if (cur >= frames.length - 1) {
          setPlaying(false);
          return cur;
        }
        return cur + 1;
      });
    }, Math.max(250, Math.round(1100 / speed)));
    return () => clearInterval(t);
  }, [playing, speed, frames.length]);

  if (!frames.length) {
    return <p className="muted">No code timeline snapshots recorded for this session yet.</p>;
  }

  const cur = frames[Math.min(idx, frames.length - 1)];
  const mmss = (s) => `${String(Math.floor((s || 0) / 60)).padStart(2, "0")}:${String(Math.floor((s || 0) % 60)).padStart(2, "0")}`;

  return (
    <div>
      <div className="row between" style={{ marginBottom: 8 }}>
        <div className="row" style={{ gap: 6 }}>
          <button type="button" className="primary small-btn" onClick={() => { if (idx >= frames.length - 1) setIdx(0); setPlaying(!playing); }}>
            {playing ? "⏸ Pause" : "▶ Play replay"}
          </button>
          {[1, 2, 4].map((sp) => (
            <button key={sp} type="button" className={"small-btn" + (speed === sp ? " primary" : "")} onClick={() => setSpeed(sp)}>{sp}×</button>
          ))}
        </div>
        <div className="row" style={{ gap: 8 }}>
          <span className={"tag " + (cur.event_type === "submit" ? "pass" : cur.event_type === "run" ? "open" : "")}>
            {cur.event_type}
          </span>
          <span className="tag">{cur.language || "python"}</span>
          <small className="muted">
            Frame {idx + 1}/{frames.length} · ⏱ {mmss(cur.elapsed_s)} · {cur.question_title || `Q#${cur.question_id}`}
          </small>
        </div>
      </div>

      <input
        type="range"
        min={0}
        max={Math.max(0, frames.length - 1)}
        value={idx}
        onChange={(e) => { setPlaying(false); setIdx(Number(e.target.value)); }}
        style={{ marginBottom: 8 }}
      />

      <div className="live-editor-box">
        <Editor
          height="280px"
          language={cur.language === "cpp" ? "cpp" : cur.language || "python"}
          theme={theme === "dark" ? "sim-dark" : "sim-light"}
          beforeMount={defineMonacoThemes}
          value={cur.code || ""}
          options={{ readOnly: true, domReadOnly: true, minimap: { enabled: false }, fontSize: 13, automaticLayout: true, scrollBeyondLastLine: false }}
        />
      </div>
    </div>
  );
}
