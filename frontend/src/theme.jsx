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

export function ThemeToggle() {
  const t = useTheme();
  return (
    <button className="ghost theme-toggle" title="Switch light / dark theme" onClick={() => setTheme(t === "dark" ? "light" : "dark")}>
      {t === "dark" ? "☀ Light" : "☾ Dark"}
    </button>
  );
}

export function defineMonacoThemes(monaco) {
  monaco.editor.defineTheme("sim-dark", {
    base: "vs-dark", inherit: true, rules: [],
    colors: { "editor.background": "#1A140E", "editor.foreground": "#F2ECE4", "editor.lineHighlightBackground": "#222E20",
              "editorLineNumber.foreground": "#9E9587", "editorLineNumber.activeForeground": "#D3A16E", "editor.selectionBackground": "#402512CC",
              "editorCursor.foreground": "#D3A16E", "editorGutter.background": "#1A140E", "editorWidget.background": "#222E20" },
  });
  monaco.editor.defineTheme("sim-light", {
    base: "vs", inherit: true, rules: [],
    colors: { "editor.background": "#F4F7F8", "editor.foreground": "#2E3A3A", "editor.lineHighlightBackground": "#CED9DD88",
              "editorLineNumber.foreground": "#5C6A73", "editorLineNumber.activeForeground": "#263D20", "editor.selectionBackground": "#9DADA366",
              "editorCursor.foreground": "#263D20", "editorGutter.background": "#F4F7F8", "editorWidget.background": "#EEF3F5" },
  });
}
