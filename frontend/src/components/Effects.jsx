import { createContext, useCallback, useContext, useEffect, useState } from "react";

/* ---------- Global Toast Notifications ---------- */
const ToastCtx = createContext(() => {});

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((text, kind = "ok") => {
    const id = Date.now() + Math.random();
    setItems((prev) => [...prev.slice(-3), { id, text, kind }]);
    setTimeout(() => setItems((prev) => prev.filter((x) => x.id !== id)), 3400);
  }, []);

  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toast-stack" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={"toast " + t.kind}>
            <span>{t.kind === "error" ? "⚠" : t.kind === "info" ? "✦" : "✓"}</span>
            <span>{t.text}</span>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);

/* ---------- Optional Subtle Web Audio Chimes (zero asset files) ---------- */
export function isSoundEnabled() {
  try { return localStorage.getItem("sound_fx") !== "off"; } catch { return true; }
}

export function setSoundEnabled(on) {
  try { localStorage.setItem("sound_fx", on ? "on" : "off"); } catch { /* ignore */ }
  window.dispatchEvent(new Event("sound-change"));
}

export function playChime(kind = "pass") {
  if (!isSoundEnabled()) return;
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx();
    const notes = kind === "complete" ? [523.25, 659.25, 783.99, 1046.5]
      : kind === "chat" ? [660, 880]
      : [523.25, 659.25, 783.99];
    notes.forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      const t0 = ctx.currentTime + i * 0.085;
      gain.gain.setValueAtTime(0.0001, t0);
      gain.gain.exponentialRampToValueAtTime(0.06, t0 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.24);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t0);
      osc.stop(t0 + 0.26);
    });
    setTimeout(() => ctx.close().catch(() => {}), 800);
  } catch { /* ignore autoplay restrictions */ }
}

/* ---------- Lightweight Palette-Matched Canvas Confetti ---------- */
export function fireConfetti() {
  try {
    const dark = document.documentElement.getAttribute("data-theme") !== "light";
    const palette = dark
      ? ["#D3A16E", "#B55E28", "#88B07B", "#F2ECE4", "#E3B584"]
      : ["#263D20", "#5C6A73", "#9DADA3", "#2E3A3A", "#698672"];
    const cv = document.createElement("canvas");
    cv.style.cssText = "position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:200";
    cv.width = window.innerWidth;
    cv.height = window.innerHeight;
    document.body.appendChild(cv);
    const ctx = cv.getContext("2d");
    const pieces = Array.from({ length: 68 }, () => ({
      x: cv.width * (0.25 + Math.random() * 0.5),
      y: cv.height * 0.28,
      vx: (Math.random() - 0.5) * 11,
      vy: -Math.random() * 10 - 3,
      w: 6 + Math.random() * 5,
      h: 4 + Math.random() * 4,
      rot: Math.random() * Math.PI * 2,
      vr: (Math.random() - 0.5) * 0.25,
      color: palette[Math.floor(Math.random() * palette.length)],
      life: 1,
    }));
    let frame = 0;
    const step = () => {
      frame += 1;
      ctx.clearRect(0, 0, cv.width, cv.height);
      let alive = false;
      for (const p of pieces) {
        p.x += p.vx;
        p.y += p.vy;
        p.vy += 0.28;
        p.rot += p.vr;
        p.life -= 0.013;
        if (p.life > 0 && p.y < cv.height + 20) {
          alive = true;
          ctx.save();
          ctx.globalAlpha = Math.max(0, p.life);
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rot);
          ctx.fillStyle = p.color;
          ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
          ctx.restore();
        }
      }
      if (alive && frame < 120) requestAnimationFrame(step);
      else cv.remove();
    };
    requestAnimationFrame(step);
  } catch { /* ignore */ }
}

/* ---------- Animated Circular SVG Score Gauge ---------- */
export function ScoreRing({ value = 0, size = 112, stroke = 9, label = "Score", sub = "" }) {
  const [shown, setShown] = useState(0);
  const clamped = Math.max(0, Math.min(100, Number(value) || 0));

  useEffect(() => {
    let raf = 0;
    const t0 = performance.now();
    const dur = 680;
    const tick = (now) => {
      const p = Math.min(1, (now - t0) / dur);
      const ease = 1 - Math.pow(1 - p, 3);
      setShown(Math.round(clamped * ease * 10) / 10);
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [clamped]);

  const r = (size - stroke) / 2;
  const circ = 2 * Math.PI * r;
  const offset = circ * (1 - shown / 100);

  return (
    <div className="score-ring" style={{ width: size, height: size }}>
      <svg width={size} height={size}>
        <circle cx={size / 2} cy={size / 2} r={r} stroke="var(--line)" strokeWidth={stroke} fill="none" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke="var(--brand)"
          strokeWidth={stroke}
          strokeLinecap="round"
          fill="none"
          strokeDasharray={circ}
          strokeDashoffset={offset}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>
      <div className="score-ring-center">
        <strong>{Math.round(shown)}%</strong>
        <small>{sub || label}</small>
      </div>
    </div>
  );
}

/* ---------- Shimmer Skeleton Loader ---------- */
export function SkeletonCards({ count = 3 }) {
  return (
    <div className="grid cards">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="card skel-card">
          <div className="skel line short" />
          <div className="skel line" />
          <div className="skel line med" />
        </div>
      ))}
    </div>
  );
}

/* ---------- Custom Confirm Modal (replaces window.confirm) ---------- */
export function ConfirmModal({ open, title, message, confirmLabel = "Confirm", cancelLabel = "Cancel", onConfirm, onCancel }) {
  if (!open) return null;
  return (
    <div className="modal-back" onClick={onCancel}>
      <div className="modal" onClick={(e) => e.stopPropagation()} style={{ width: "min(440px, 100%)" }}>
        <h3 style={{ marginTop: 0 }}>{title}</h3>
        <p className="muted" style={{ marginTop: 4 }}>{message}</p>
        <div className="row end">
          <button type="button" onClick={onCancel}>{cancelLabel}</button>
          <button type="button" className="primary" onClick={onConfirm}>{confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}
