import { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Alert, useLoad } from "../components/ui.jsx";
import { useColors } from "../theme.jsx";

export default function Calibration() {
  const { data, error, reload } = useLoad(() => api.admin.get("/calibration/irt"), []);
  const colors = useColors();
  const [msg, setMsg] = useState({ kind: "ok", text: "" });
  const [selectedId, setSelectedId] = useState(null);
  const [busy, setBusy] = useState(false);

  const rows = data || [];
  const selected = rows.find((r) => r.question_id === selectedId) || rows.find((r) => r.n > 0) || rows[0] || null;
  const flagged = rows.filter((r) => r.flag && r.suggested_difficulty !== null && r.suggested_discrimination !== null);

  async function applyOne(row) {
    setBusy(true);
    setMsg({ kind: "ok", text: "" });
    try {
      await api.admin.post("/calibration/apply", {
        items: [{
          question_id: row.question_id,
          difficulty: row.suggested_difficulty,
          discrimination: row.suggested_discrimination ?? row.discrimination,
        }],
      });
      setMsg({ kind: "ok", text: `Calibrated "${row.title}" -> b=${row.suggested_difficulty}, a=${row.suggested_discrimination ?? row.discrimination}.` });
      reload();
    } catch (e) {
      setMsg({ kind: "error", text: e.message });
    } finally {
      setBusy(false);
    }
  }

  async function applyAllFlagged() {
    if (!flagged.length) return;
    setBusy(true);
    setMsg({ kind: "ok", text: "" });
    try {
      const res = await api.admin.post("/calibration/apply", {
        items: flagged.map((r) => ({
          question_id: r.question_id,
          difficulty: r.suggested_difficulty,
          discrimination: r.suggested_discrimination ?? r.discrimination,
        })),
      });
      setMsg({ kind: "ok", text: `Applied joint 2PL IRT calibration to ${res.applied} flagged questions.` });
      reload();
    } catch (e) {
      setMsg({ kind: "error", text: e.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page wide-page">
      <div className="row between">
        <div>
          <h1>Joint 2PL IRT Calibration</h1>
          <p className="muted" style={{ margin: 0 }}>
            Fits both item difficulty (b) and discrimination slope (a) via regularized L-BFGS-B MAP optimization against observed candidate responses. Click any question to inspect its Item Characteristic Curve (ICC).
          </p>
        </div>
        {flagged.length > 0 && (
          <button className="primary" disabled={busy} onClick={applyAllFlagged}>
            Apply all {flagged.length} flagged
          </button>
        )}
      </div>

      <Alert>{error}</Alert>
      <Alert kind={msg.kind}>{msg.text}</Alert>

      {selected && (
        <div className="card">
          <div className="row between" style={{ marginBottom: 6 }}>
            <div>
              <h3 style={{ margin: 0 }}>Item Characteristic Curve (ICC): {selected.title}</h3>
              <small className="muted">
                {selected.subject} · Assigned: b={selected.difficulty}, a={selected.discrimination}
                {selected.suggested_difficulty !== null ? ` · MAP Calibrated: b=${selected.suggested_difficulty}, a=${selected.suggested_discrimination}` : " · Needs more answers for MAP fit"}
              </small>
            </div>
            <span className="tag open">{selected.n} responses</span>
          </div>
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={selected.icc || []}>
              <CartesianGrid strokeDasharray="3 3" stroke={colors.grid} />
              <XAxis dataKey="theta" stroke={colors.muted} label={{ value: "Candidate Ability θ", position: "insideBottom", offset: -4, fill: colors.muted, fontSize: 12 }} />
              <YAxis domain={[0, 1]} stroke={colors.muted} />
              <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--grid)", color: "var(--text)" }} />
              <Legend />
              <Line type="monotone" dataKey="assigned" name="Assigned 2PL ICC" stroke={colors.series[1]} strokeWidth={2} dot={false} isAnimationActive={false} />
              <Line type="monotone" dataKey="calibrated" name="MAP Calibrated 2PL ICC" stroke={colors.brand} strokeWidth={2.5} dot={false} connectNulls isAnimationActive={false} />
              <Line type="monotone" dataKey="empirical" name="Empirical Observed Pass Rate" stroke={colors.series[3]} strokeWidth={2} strokeDasharray="4 4" dot={{ r: 4 }} connectNulls isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      <table>
        <thead>
          <tr>
            <th>Question</th>
            <th>Subject</th>
            <th>b (cur → fit)</th>
            <th>a (cur → fit)</th>
            <th>n</th>
            <th>Residual</th>
            <th>z</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.question_id}
              className={(r.flag ? "flag " : "") + "click"}
              onClick={() => setSelectedId(r.question_id)}
              style={selected?.question_id === r.question_id ? { outline: "2px solid var(--brand)" } : undefined}
            >
              <td><strong>{r.title}</strong></td>
              <td><span className="tag">{r.subject}</span></td>
              <td>
                {r.difficulty}
                {r.suggested_difficulty !== null ? <> → <strong>{r.suggested_difficulty}</strong></> : <small className="muted"> (needs data)</small>}
              </td>
              <td>
                {r.discrimination}
                {r.suggested_discrimination !== null ? <> → <strong>{r.suggested_discrimination}</strong></> : ""}
              </td>
              <td>{r.n}</td>
              <td>{r.mean_residual}</td>
              <td>{r.z}</td>
              <td>
                {r.suggested_difficulty !== null && (
                  <button
                    className={r.flag ? "primary small-btn" : "small-btn"}
                    disabled={busy}
                    onClick={(e) => { e.stopPropagation(); applyOne(r); }}
                  >
                    Apply (a, b)
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
