import { useColors } from "../theme.jsx";
import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer } from "recharts";

export function SkillBars({ skills }) {
  return (
    <div className="skills">
      {skills.map((s) => (
        <div key={s.subject_id} className="skill">
          <div className="row between">
            <strong>{s.subject}</strong>
            <span className={"tag " + s.confidence.replace(" ", "-")}>{s.confidence}</span>
          </div>
          <div className="track" title={`${s.ci_low}% – ${s.ci_high}%`}>
            {s.n > 0 && <div className="ci" style={{ left: s.ci_low + "%", width: Math.max(1, s.ci_high - s.ci_low) + "%" }} />}
            {s.n > 0 && <div className="marker" style={{ left: s.pct + "%" }} />}
          </div>
          <small className="muted">
            {s.n === 0 ? "Not assessed yet" : `${s.pct}% (range ${s.ci_low}–${s.ci_high}%) · ${s.level} · ${s.n} question${s.n > 1 ? "s" : ""}`}
          </small>
        </div>
      ))}
    </div>
  );
}

export function SkillRadar({ skills, height = 240 }) {
  const c = useColors();
  if (skills.length < 3) return null;   // a radar needs at least three axes; the bars above already show the skills
  const data = skills.map((s) => ({ subject: s.subject, pct: s.n ? s.pct : 0 }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <RadarChart data={data} outerRadius="70%">
        <PolarGrid stroke={c.grid} />
        <PolarAngleAxis dataKey="subject" tick={{ fontSize: 11, fill: c.text }} />
        <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
        <Radar dataKey="pct" stroke={c.brand} fill={c.brand} fillOpacity={0.35} isAnimationActive={false} />
      </RadarChart>
    </ResponsiveContainer>
  );
}
