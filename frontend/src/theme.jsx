import { useEffect, useMemo, useState } from "react";

export const getTheme = () => document.documentElement.getAttribute("data-theme") || "dark";

export function setTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  try { localStorage.setItem("theme", t); } catch { /* private mode */ }
  window.dispatchEvent(new Event("theme-change"));
}

export function useTheme() {
  const [t, setT] = useState(getTheme());
  useEffect(() => {
    const h = () => setT(getTheme());
    window.addEventListener("theme-change", h);
    return () => window.removeEventListener("theme-change", h);
  }, []);
  return t;
}

/** Reads the active palette so SVG charts and the code editor match the theme. */
export function useColors() {
  const t = useTheme();
  return useMemo(() => {
    const cs = getComputedStyle(document.documentElement);
    const g = (n) => cs.getPropertyValue(n).trim();
    return { theme: t, brand: g("--brand"), accent: g("--accent"), text: g("--text"), muted: g("--muted"), grid: g("--grid"),
             series: [1, 2, 3, 4, 5, 6].map((i) => g("--c" + i)) };
  }, [t]);
}

export function ThemeToggle({ compact = false }) {
  const t = useTheme();
  const isDark = t === "dark";
  return (
    <button
      type="button"
      className={"theme-toggle-pill" + (isDark ? " is-dark" : " is-light") + (compact ? " compact" : "")}
      title={isDark ? "Switch to Daylight (Light) theme" : "Switch to Starlit (Dark) theme"}
      aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
      onClick={() => setTheme(isDark ? "light" : "dark")}
    >
      <span className="theme-orb" aria-hidden="true">
        {isDark ? (
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="4.5" fill="currentColor" />
            <path d="M12 2.5v2M12 19.5v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2.5 12h2M19.5 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
          </svg>
        ) : (
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
            <path d="M20.5 14.5A8.5 8.5 0 119.5 3.5a6.8 6.8 0 0011 11z" fill="currentColor" fillOpacity="0.22" />
          </svg>
        )}
      </span>
      {!compact && <span className="theme-toggle-label">{isDark ? "Daylight" : "Nightfall"}</span>}
    </button>
  );
}

export function defineMonacoThemes(monaco) {
  monaco.editor.defineTheme("sim-dark", {
    base: "vs-dark", inherit: true, rules: [],
    colors: {
      "editor.background": "#101922",
      "editor.foreground": "#EFE9DE",
      "editor.lineHighlightBackground": "#182634",
      "editorLineNumber.foreground": "#6D8291",
      "editorLineNumber.activeForeground": "#EE7A68",
      "editor.selectionBackground": "#2574B844",
      "editorCursor.foreground": "#EE7A68",
      "editorGutter.background": "#101922",
      "editorWidget.background": "#15222E",
    },
  });
  monaco.editor.defineTheme("sim-light", {
    base: "vs", inherit: true, rules: [],
    colors: {
      "editor.background": "#FBF8F1",
      "editor.foreground": "#1B2E2B",
      "editor.lineHighlightBackground": "#E5EFEA99",
      "editorLineNumber.foreground": "#738884",
      "editorLineNumber.activeForeground": "#DF6252",
      "editor.selectionBackground": "#2574B82A",
      "editorCursor.foreground": "#DF6252",
      "editorGutter.background": "#FBF8F1",
      "editorWidget.background": "#F5F0E5",
    },
  });
}
