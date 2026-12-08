import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getTheme, setTheme } from "../theme.jsx";
import { isSoundEnabled, setSoundEnabled, useToast } from "./Effects.jsx";
import { Icon } from "./Icons.jsx";

export default function CommandPalette({ actions = [] }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const nav = useNavigate();
  const toast = useToast();

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
        setQ("");
        setSel(0);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    const onCustom = () => { setOpen(true); setQ(""); setSel(0); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("open-command-palette", onCustom);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("open-command-palette", onCustom);
    };
  }, []);

  const allItems = useMemo(() => [
    ...actions,
    {
      label: "Toggle Light / Dark Theme",
      group: "Preferences",
      icon: "sparkles",
      run: () => {
        const next = getTheme() === "dark" ? "light" : "dark";
        setTheme(next);
        toast(`Switched to ${next === "dark" ? "Woodland Dark" : "Frosted Light"} theme`);
      },
    },
    {
      label: isSoundEnabled() ? "Mute Sound Effects" : "Enable Sound Effects",
      group: "Preferences",
      icon: isSoundEnabled() ? "sound-off" : "sound-on",
      run: () => {
        const next = !isSoundEnabled();
        setSoundEnabled(next);
        toast(next ? "Sound chimes enabled" : "Sound chimes muted", "info");
      },
    },
  ], [actions, toast]);

  const filtered = useMemo(() => {
    const term = q.trim().toLowerCase();
    if (!term) return allItems;
    return allItems.filter((a) => `${a.label} ${a.group || ""} ${a.hint || ""}`.toLowerCase().includes(term));
  }, [allItems, q]);

  const execute = (item) => {
    if (!item) return;
    setOpen(false);
    if (item.run) item.run();
    else if (item.to) nav(item.to);
  };

  if (!open) return null;

  return (
    <div className="modal-back cmd-back" onClick={() => setOpen(false)}>
      <div className="cmd-box" onClick={(e) => e.stopPropagation()}>
        <div className="cmd-input-row">
          <Icon name="search" size={18} />
          <input
            autoFocus
            value={q}
            onChange={(e) => { setQ(e.target.value); setSel(0); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(filtered.length - 1, s + 1)); }
              else if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(0, s - 1)); }
              else if (e.key === "Enter") { e.preventDefault(); execute(filtered[sel]); }
            }}
            placeholder="Jump to a page, tool, or setting… (↑↓ Enter)"
          />
          <kbd>ESC</kbd>
        </div>
        <div className="cmd-list">
          {filtered.length === 0 && <div className="muted" style={{ padding: 14, textAlign: "center" }}>No matching commands.</div>}
          {filtered.map((item, i) => (
            <button
              key={item.label + i}
              type="button"
              className={"cmd-item" + (i === sel ? " on" : "")}
              onMouseEnter={() => setSel(i)}
              onClick={() => execute(item)}
            >
              <span className="row" style={{ gap: 8 }}>
                <Icon name={item.icon || "dashboard"} size={15} />
                <span>{item.label}</span>
              </span>
              <small className="muted">{item.group || ""}</small>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

export function CommandButton() {
  return (
    <button
      type="button"
      className="cmd-trigger"
      onClick={() => window.dispatchEvent(new Event("open-command-palette"))}
      title="Quick Command Palette (Ctrl+K)"
    >
      <Icon name="search" size={14} />
      <span>Quick jump</span>
      <kbd>Ctrl K</kbd>
    </button>
  );
}
