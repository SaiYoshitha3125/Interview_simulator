import { useMemo, useState } from "react";
import { api } from "../api.js";
import { Alert, Field, Modal, useLoad } from "../components/ui.jsx";

const blank = (subject_id) => ({
  subject_id, title: "", prompt: "", function_name: "solve", starter_code: "def solve(x):\n    pass\n", difficulty: 0, discrimination: 1,
  compare: "exact", reference_loop_depth: "", is_active: true, reference_solution: "", setup_sql: "",
  approach_patterns: "{}", secondary: "[]", tests: [{ args: "[]", expected: "null", edge: false, hidden: false, weight: "" }],
});

function toForm(q) {
  return { ...q, reference_loop_depth: q.reference_loop_depth ?? "", approach_patterns: JSON.stringify(q.approach_patterns || {}),
    secondary: JSON.stringify(q.secondary || []),
    tests: q.test_cases.map((t) => ({ args: JSON.stringify(t.args), expected: JSON.stringify(t.expected), edge: !!t.edge, hidden: !!t.hidden, weight: t.weight ?? "", setup_sql: t.setup_sql || "" })) };
}

export function formToPayload(f) {
  const j = (s, what) => { try { return JSON.parse(s); } catch { throw new Error(`${what} is not valid JSON`); } };
  return {
    subject_id: Number(f.subject_id), title: f.title, prompt: f.prompt, function_name: f.function_name, starter_code: f.starter_code,
    difficulty: Number(f.difficulty), discrimination: Number(f.discrimination), compare: f.compare, is_active: f.is_active,
    reference_solution: f.reference_solution, setup_sql: f.setup_sql || "", reference_loop_depth: f.reference_loop_depth === "" ? null : Number(f.reference_loop_depth),
    approach_patterns: j(f.approach_patterns, "Approach patterns"), secondary: j(f.secondary, "Secondary subjects"),
    test_cases: f.tests.map((t, i) => ({ args: j(t.args, `Test ${i + 1} args`), expected: j(t.expected, `Test ${i + 1} expected`),
      edge: t.edge, hidden: t.hidden, weight: t.weight === "" ? null : Number(t.weight), setup_sql: t.setup_sql ? t.setup_sql : null })),
  };
}

function Editor({ initial, subjects, onClose, onSaved }) {
  const [f, setF] = useState(initial);
  const [err, setErr] = useState("");
  const [val, setVal] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const setTest = (i, k, v) => setF({ ...f, tests: f.tests.map((t, x) => (x === i ? { ...t, [k]: v } : t)) });

  async function save() {
    setErr("");
    try {
      const body = formToPayload(f);
      const q = f.id ? await api.admin.put("/questions/" + f.id, body) : await api.admin.post("/questions", body);
      onSaved(q);
    } catch (e) { setErr(e.message); }
  }
  async function validate() {
    setErr(""); setVal(null);
    try {
      let id = f.id;
      const body = formToPayload(f);
      const q = id ? await api.admin.put("/questions/" + id, body) : await api.admin.post("/questions", body);
      setF({ ...f, id: q.id });
      setVal(await api.admin.post(`/questions/${q.id}/validate`));
    } catch (e) { setErr(e.message); }
  }

  return (
    <Modal title={f.id ? `Edit question #${f.id}` : "New question"} onClose={onClose} wide>
      <div className="grid two">
        <Field label="Subject"><select value={f.subject_id} onChange={set("subject_id")}>{subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
        <Field label="Title"><input value={f.title} onChange={set("title")} /></Field>
        <Field label="Function name" hint="Candidates must define this function."><input value={f.function_name} onChange={set("function_name")} /></Field>
        <Field label="Compare mode" hint="'sorted' ignores list order."><select value={f.compare} onChange={set("compare")}><option>exact</option><option>sorted</option></select></Field>
        <Field label="Difficulty b" hint="−4 easy … +4 hard"><input type="number" step="0.1" value={f.difficulty} onChange={set("difficulty")} /></Field>
        <Field label="Discrimination a" hint="Higher = separates strong and weak candidates more sharply"><input type="number" step="0.1" value={f.discrimination} onChange={set("discrimination")} /></Field>
      </div>
      <Field label="Prompt (use `backticks` for code)"><textarea rows={4} value={f.prompt} onChange={set("prompt")} /></Field>
      <div className="grid two">
        <Field label="Starter code"><textarea className="mono" rows={5} value={f.starter_code} onChange={set("starter_code")} /></Field>
        <Field label="Reference solution (admin only)"><textarea className="mono" rows={5} value={f.reference_solution} onChange={set("reference_solution")} /></Field>
      </div>
      <Field label="SQL schema and data (SQL questions only)" hint="When filled, the candidate's function receives an open sqlite3 connection loaded with this script as its first argument. Leave empty for normal Python questions.">
        <textarea className="mono" rows={3} value={f.setup_sql} onChange={set("setup_sql")} />
      </Field>
      <h4>Test cases</h4>
      <table className="tight">
        <thead><tr><th>Args (JSON list)</th><th>Expected (JSON)</th><th>Edge</th><th>Hidden</th><th>Weight</th>{f.setup_sql.trim() && <th>Own data (SQL)</th>}<th /></tr></thead>
        <tbody>
          {f.tests.map((t, i) => (
            <tr key={i}>
              <td><input className="mono" value={t.args} onChange={(e) => setTest(i, "args", e.target.value)} /></td>
              <td><input className="mono" value={t.expected} onChange={(e) => setTest(i, "expected", e.target.value)} /></td>
              <td><input type="checkbox" checked={t.edge} onChange={(e) => setTest(i, "edge", e.target.checked)} /></td>
              <td><input type="checkbox" checked={t.hidden} onChange={(e) => setTest(i, "hidden", e.target.checked)} /></td>
              <td><input type="number" step="0.5" value={t.weight} placeholder="auto" onChange={(e) => setTest(i, "weight", e.target.value)} /></td>
              {f.setup_sql.trim() && <td><textarea className="mono" rows={1} placeholder="optional" value={t.setup_sql || ""} onChange={(e) => setTest(i, "setup_sql", e.target.value)} /></td>}
              <td><button className="ghost" onClick={() => setF({ ...f, tests: f.tests.filter((_, x) => x !== i) })}>✕</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <button onClick={() => setF({ ...f, tests: [...f.tests, { args: "[]", expected: "null", edge: false, hidden: false, weight: "", setup_sql: "" }] })}>+ Add test</button>
      <div className="grid two">
        <Field label="Approach patterns (JSON)" hint='e.g. {"recursion": true, "max_loop_depth": 1, "uses_any": ["deque"]}'><textarea className="mono" rows={2} value={f.approach_patterns} onChange={set("approach_patterns")} /></Field>
        <Field label="Secondary subjects (JSON)" hint='e.g. [{"subject_id": 1, "lambda": 0.2}]'><textarea className="mono" rows={2} value={f.secondary} onChange={set("secondary")} /></Field>
        <Field label="Reference loop depth" hint="Deeper nesting lowers the efficiency score"><input type="number" min="0" value={f.reference_loop_depth} onChange={set("reference_loop_depth")} /></Field>
        <Field label="Active"><input type="checkbox" checked={f.is_active} onChange={set("is_active")} /></Field>
      </div>
      <Alert>{err}</Alert>
      {val && <Alert kind={val.all_passed ? "ok" : "error"}>{val.all_passed ? "Reference solution passes every test ✓" : "Some tests failed: " + (val.fatal || val.tests.map((t, i) => (t.passed ? "" : `#${i + 1} ${t.error || "got " + t.got}`)).filter(Boolean).join("; "))}</Alert>}
      <div className="row end"><button onClick={validate}>Save &amp; validate reference</button><button className="primary" onClick={save}>Save</button></div>
    </Modal>
  );
}

export default function Questions() {
  const subs = useLoad(() => api.admin.get("/subjects"), []);
  const { data, error, reload } = useLoad(() => api.admin.get("/questions"), []);
  const [editing, setEditing] = useState(null);
  const [filter, setFilter] = useState("");
  const [msg, setMsg] = useState("");
  const names = useMemo(() => Object.fromEntries((subs.data || []).map((s) => [s.id, s.name])), [subs.data]);
  const rows = (data || []).filter((q) => !filter || String(q.subject_id) === filter);

  async function del(q) {
    if (!window.confirm(`Delete "${q.title}"? Questions with history are deactivated instead.`)) return;
    try { await api.admin.del("/questions/" + q.id); reload(); } catch (e) { setMsg(e.message); }
  }
  async function exportJson() {
    const d = await api.admin.get("/export");
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" })), download: "question-bank.json" });
    a.click();
  }
  async function importJson(e) {
    const file = e.target.files[0]; if (!file) return;
    try { const r = await api.admin.post("/import", JSON.parse(await file.text())); setMsg(`Imported: ${r.created} created, ${r.updated} updated`); reload(); subs.reload(); } catch (x) { setMsg(x.message); }
    e.target.value = "";
  }

  return (
    <div className="page">
      <div className="row between">
        <h1>Questions</h1>
        <div className="row">
          <select value={filter} onChange={(e) => setFilter(e.target.value)}><option value="">All subjects</option>{(subs.data || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
          <button onClick={exportJson}>Export JSON</button>
          <label className="button">Import JSON<input type="file" accept="application/json" hidden onChange={importJson} /></label>
          <button className="primary" disabled={!subs.data?.length} onClick={() => setEditing(blank(subs.data[0].id))}>+ New question</button>
        </div>
      </div>
      <Alert>{error || msg}</Alert>
      <table>
        <thead><tr><th>#</th><th>Title</th><th>Subject</th><th>b</th><th>a</th><th>Tests</th><th>v</th><th>Active</th><th /></tr></thead>
        <tbody>
          {rows.map((q) => (
            <tr key={q.id} className={q.is_active ? "" : "dim"}>
              <td>{q.id}</td><td>{q.title}</td><td>{names[q.subject_id]}</td><td>{q.difficulty}</td><td>{q.discrimination}</td>
              <td>{q.test_cases.length}</td><td>{q.version}</td><td>{q.is_active ? "yes" : "no"}</td>
              <td className="nowrap"><button onClick={() => setEditing(toForm(q))}>Edit</button> <button className="ghost" onClick={() => del(q)}>Delete</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && <Editor initial={editing} subjects={subs.data || []} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload(); }} />}
    </div>
  );
}
