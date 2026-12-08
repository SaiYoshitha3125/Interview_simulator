import { useEffect, useRef, useState } from "react";
import { fmtTime } from "./ui.jsx";

export default function LiveChatPanel({ messages = [], onSend, selfRole = "candidate", disabled = false, placeholder = "Type a message…" }) {
  const [draft, setDraft] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages.length]);

  function submit(e) {
    e.preventDefault();
    const clean = draft.trim();
    if (!clean || disabled) return;
    const ok = onSend(clean);
    if (ok !== false) setDraft("");
  }

  return (
    <div className="chat-panel">
      <div className="chat-list">
        {messages.length === 0 && (
          <p className="muted chat-empty">No messages yet. Say hello or share hints and questions here.</p>
        )}
        {messages.map((m) => {
          const mine = m.sender_role === selfRole;
          return (
            <div key={m.id || `${m.created_at}-${m.text}`} className={"chat-msg" + (mine ? " mine" : "")}>
              <div className="chat-meta">
                <strong>{m.sender_name}</strong>
                <span className={"tag " + (m.sender_role === "interviewer" ? "open" : "pass")}>
                  {m.sender_role === "interviewer" ? "Interviewer" : "Candidate"}
                </span>
                <small className="muted">{m.created_at ? fmtTime(m.created_at) : ""}</small>
              </div>
              <div className="chat-bubble">{m.text}</div>
            </div>
          );
        })}
        <div ref={endRef} />
      </div>
      <form className="chat-form" onSubmit={submit}>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={disabled ? "Connecting to chat…" : placeholder}
          disabled={disabled}
          maxLength={2000}
        />
        <button type="submit" className="primary small-btn" disabled={disabled || !draft.trim()}>Send</button>
      </form>
    </div>
  );
}
