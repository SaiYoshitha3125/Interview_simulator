import { useCallback, useEffect, useState } from "react";

export function useLoad(fn, deps = [], every = 0) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try { setData(await fn()); setError(""); } catch (e) { setError(e.message); if (e.status === 401) window.dispatchEvent(new Event("admin-expired")); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    load();
    if (!every) return undefined;
    const t = setInterval(load, every);
    return () => clearInterval(t);
  }, [load, every]);
  return { data, error, reload: load, setData };
}

export function Modal({ title, onClose, children, wide }) {
  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={"modal" + (wide ? " wide" : "")}>
        <div className="row between"><h3>{title}</h3><button className="ghost" onClick={onClose}>✕</button></div>
        {children}
      </div>
    </div>
  );
}

export const Field = ({ label, hint, children }) => (
  <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>
);

export const Alert = ({ kind = "error", children }) => (children ? <div className={"alert " + kind}>{children}</div> : null);

export function Md({ text }) {
  return (
    <div className="md">
      {String(text || "").split(/\n\n+/).map((p, i) => (
        <p key={i}>{p.split("`").map((s, j) => (j % 2 ? <code key={j}>{s}</code> : s))}</p>
      ))}
    </div>
  );
}

/** Parses an ISO timestamp as UTC even when the server omitted the trailing Z. */
export const parseUtc = (d) => (d ? new Date(/(Z|[+-]\d\d:?\d\d)$/.test(d) ? d : d + "Z") : null);
export const fmtDate = (d) => (d ? parseUtc(d).toLocaleString() : "—");
export const fmtDay = (d) => parseUtc(d).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
export const fmtTime = (d) => parseUtc(d).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });

export const fmtDuration = (s) => (s < 60 ? `${s} s` : `${Math.round(s / 60)} min`);
