import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Alert, fmtDate, fmtDuration, useLoad } from "../components/ui.jsx";
import { useColors } from "../theme.jsx";

const COLS = [["student_name", "Student"], ["student_email", "Email"], ["course_name", "Course"], ["score", "Score"], ["ability_score", "Ability"], ["grade", "Grade"],
  ["marks_obtained", "Marks"], ["percent_marks", "Marks %"], ["questions_answered", "Questions"], ["avg_tests_passed", "Tests %"],
  ["duration_s", "Time"], ["completed_at", "Date"]];

export default function Reports() {
  const colors = useColors();
  const courses = useLoad(() => api.admin.get("/courses"), []);
  const [course, setCourse] = useState("");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState({ key: "completed_at", dir: -1 });
  const qs = course ? "?course_id=" + course : "";
  const results = useLoad(() => api.admin.get("/results" + qs), [course]);
  const sum = useLoad(() => api.admin.get("/reports/summary" + qs), [course]);
  const [msg, setMsg] = useState("");

  const rows = useMemo(() => {
    const t = q.trim().toLowerCase();
    const list = (results.data || []).filter((r) => !t || `${r.student_name} ${r.student_email}`.toLowerCase().includes(t));
    return [...list].sort((a, b) => {
      const x = a[sort.key], y = b[sort.key];
      return (typeof x === "number" ? x - y : String(x ?? "").localeCompare(String(y ?? ""))) * sort.dir;
    });
  }, [results.data, q, sort]);
  const s = sum.data;
  const grade = s ? Object.entries(s.grades).map(([g, n]) => ({ g, n })) : [];
  const gcolor = { A: colors.series[3], B: colors.series[3], C: colors.series[0], D: colors.series[4], F: colors.series[2] };
  const head = (k, l) => (
    <th key={k} className="sort" onClick={() => setSort({ key: k, dir: sort.key === k ? -sort.dir : -1 })}>{l}{sort.key === k ? (sort.dir > 0 ? " ▲" : " ▼") : ""}</th>
  );
  const dl = async () => { try { await api.admin.download("/results.csv" + qs, "exam-results.csv"); } catch (e) { setMsg(e.message); } };

  return (
    <div className="page">
      <div className="row between noprint">
        <h1>Exam report</h1>
        <div className="row">
          <select style={{ width: "auto" }} value={course} onChange={(e) => setCourse(e.target.value)}>
            <option value="">All courses</option>{(courses.data || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <button onClick={dl}>Download CSV</button>
          <button className="primary" onClick={() => window.print()}>Print report</button>
        </div>
      </div>
      <p className="muted">Generated {new Date().toLocaleString()}{course ? " · " + (courses.data || []).find((c) => String(c.id) === course)?.name : " · all courses"}. Score (0 to 100) is the credit earned with harder questions weighted more; Ability is the adaptive model's more cautious estimate. Marks add up partial credit per answered question.</p>
      <Alert>{results.error || sum.error || msg}</Alert>
      {s && (
        <>
          <div className="grid cards">
            {[["Exams taken", s.exams], ["Students examined", s.students_examined], ["Average score", s.avg_score + "%"], ["Median score", s.median_score + "%"],
              [`Pass rate (≥ ${s.pass_mark}%)`, s.pass_rate + "%"]].map(([k, v]) => <div key={k} className="card stat"><b>{v}</b><span>{k}</span></div>)}
          </div>
          <div className="grid two">
            <div className="card">
              <h3>Grade distribution</h3>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={grade}><CartesianGrid strokeDasharray="3 3" stroke={colors.grid} /><XAxis dataKey="g" stroke={colors.muted} /><YAxis allowDecimals={false} stroke={colors.muted} />
                  <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--grid)", color: "var(--text)" }} />
                  <Bar dataKey="n" name="Students" isAnimationActive={false}>{grade.map((d) => <Cell key={d.g} fill={gcolor[d.g]} />)}</Bar></BarChart>
              </ResponsiveContainer>
            </div>
            <div className="card">
              <h3>Average score by course</h3>
              <table className="tight"><thead><tr><th>Course</th><th>Exams</th><th>Avg</th><th>Pass rate</th></tr></thead>
                <tbody>{s.by_course.length === 0 && <tr><td colSpan={4} className="muted">No exams yet.</td></tr>}
                  {s.by_course.map((c) => <tr key={c.course}><td>{c.course}</td><td>{c.exams}</td><td>{c.avg}%</td><td>{c.pass_rate}%</td></tr>)}</tbody></table>
              <h3>Average by subject</h3>
              <div className="bars">{s.by_subject.map((x) => (
                <div className="barrow" key={x.subject}><small>{x.subject}</small><div><i style={{ width: x.avg + "%" }} /></div><span>{x.avg}%</span></div>))}</div>
            </div>
          </div>
          <div className="grid two">
            <div className="card"><h3>Top scores</h3>{s.top.map((t, i) => <div key={i} className="row between"><span>{t.name} <small className="muted">{t.course}</small></span><strong>{t.score}%</strong></div>)}</div>
            <div className="card"><h3>Lowest scores</h3>{s.bottom.map((t, i) => <div key={i} className="row between"><span>{t.name} <small className="muted">{t.course}</small></span><strong>{t.score}%</strong></div>)}</div>
          </div>
        </>
      )}
      <div className="row between noprint"><h3>All exam records ({rows.length})</h3><input style={{ maxWidth: 260 }} placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <h3 style={{ display: "none" }} className="printonly">All exam records</h3>
      <table>
        <thead><tr>{COLS.map(([k, l]) => head(k, l))}<th className="noprint" /></tr></thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={13} className="muted">No exams have been taken yet.</td></tr>}
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.student_name}</td><td>{r.student_email || "—"}</td><td>{r.course_name || "—"}</td><td><strong>{r.score}%</strong></td><td>{r.ability_score}%</td>
              <td><span className={"tag " + r.grade}>{r.grade}</span></td><td>{r.marks_obtained}/{r.marks_total}</td><td>{r.percent_marks}%</td>
              <td>{r.questions_answered}</td><td>{r.avg_tests_passed}%</td><td>{fmtDuration(r.duration_s)}</td><td>{fmtDate(r.completed_at)}</td>
              <td className="noprint"><Link to={"/admin/sessions/" + r.session_id}>Details</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
      {s && s.not_taken.length > 0 && (
        <div className="card">
          <h3>Registered students who have not taken an exam ({s.not_taken.length})</h3>
          <p>{s.not_taken.map((x) => `${x.name} (${x.email})`).join(" · ")}</p>
        </div>
      )}
    </div>
  );
}
