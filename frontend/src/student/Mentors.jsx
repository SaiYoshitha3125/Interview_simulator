import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { Alert, fmtDate, fmtDay, fmtTime, useLoad } from "../components/ui.jsx";

export default function Mentors() {
  const [params] = useSearchParams();
  const courses = useLoad(() => api.courses(), []);
  const [courseId, setCourseId] = useState(0);
  const mentors = useLoad(() => api.student.mentors(courseId), [courseId]);
  const [sel, setSel] = useState(null);
  const slots = useLoad(() => (sel ? api.student.slots(sel.id) : Promise.resolve([])), [sel?.id]);
  const [slot, setSlot] = useState(null);
  const [topic, setTopic] = useState(() => params.get("topic") || "");
  const [bookCourse, setBookCourse] = useState(() => params.get("course_id") || "");
  const [sessionType, setSessionType] = useState("mentor_chat");
  const [msg, setMsg] = useState({ kind: "error", text: "" });
  const [done, setDone] = useState(null);
  const preselected = useRef(false);

  useEffect(() => {
    const mid = Number(params.get("mentor_id") || 0);
    if (!preselected.current && mid && mentors.data?.length) {
      const found = mentors.data.find((m) => m.id === mid);
      if (found) {
        setSel(found);
        preselected.current = true;
      }
    }
  }, [mentors.data, params]);

  const byDay = useMemo(() => {
    const g = {};
    (slots.data || []).forEach((s) => { (g[fmtDay(s.start_at)] ||= []).push(s); });
    return Object.entries(g);
  }, [slots.data]);

  async function book() {
    setMsg({ kind: "error", text: "" });
    try {
      const b = await api.student.book({
        slot_id: slot.id,
        topic,
        course_id: bookCourse ? Number(bookCourse) : null,
        session_type: sessionType,
      });
      setDone(b); setSlot(null); setTopic(""); slots.reload(); mentors.reload();
    } catch (e) { setMsg({ kind: "error", text: e.message }); slots.reload(); }
  }
  const pickMentor = (m) => { setSel(m); setSlot(null); setDone(null); setBookCourse(""); setSessionType("mentor_chat"); };

  return (
    <>
      <div className="row between"><h1>Book a mentor</h1>
        <select style={{ width: "auto" }} value={courseId} onChange={(e) => { setCourseId(Number(e.target.value)); setSel(null); }}>
          <option value={0}>All courses</option>
          {(courses.data || []).map((c) => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
        </select>
      </div>
      <Alert>{mentors.error}</Alert>
      {done && (
        <div className="alert ok">
          Booked {done.session_type === "live_interview" ? "a live coding interview" : "a mentor session"} with <strong>{done.mentor_name}</strong> on {fmtDate(done.start_at)}.
          {" "}The in-app room opens 10 minutes before the start.{" "}
          <Link to="/student/meetings">See my meetings →</Link>
        </div>
      )}
      <div className="grid two">
        <div>
          {(mentors.data || []).length === 0 && <p className="muted">No mentors available for this course yet.</p>}
          {(mentors.data || []).map((m) => (
            <div key={m.id} className={"card mentor" + (sel?.id === m.id ? " on" : "")} onClick={() => pickMentor(m)}>
              <div className="row between"><h3>{m.name}</h3><span className="tag open">{m.free_slots} free slots</span></div>
              <p className="muted">{m.bio || "—"}</p>
              <div>{m.courses.map((c) => <span key={c} className="tag" style={{ marginRight: 4 }}>{c}</span>)}</div>
            </div>
          ))}
        </div>
        <div className="card">
          {!sel && <p className="muted">Choose a mentor to see their available times. Times are shown in your local time zone.</p>}
          {sel && (
            <>
              <h3>{sel.name}: pick a time</h3>
              {byDay.length === 0 && <p className="muted">No free slots right now. Please check back later.</p>}
              {byDay.map(([day, list]) => (
                <div key={day}>
                  <strong>{day}</strong>
                  <div className="slotgrid">
                    {list.map((s) => <button key={s.id} className={slot?.id === s.id ? "on" : ""} onClick={() => setSlot(s)}>{fmtTime(s.start_at)}</button>)}
                  </div>
                </div>
              ))}
              {slot && (
                <>
                  <p>Selected: <strong>{fmtDate(slot.start_at)}</strong> ({slot.duration_min} min)</p>
                  <label className="field">
                    <span>Session type</span>
                    <select
                      value={sessionType}
                      onChange={(e) => {
                        const v = e.target.value;
                        setSessionType(v);
                        if (v === "live_interview" && !bookCourse) {
                          const avail = (courses.data || []).filter((c) => !sel.course_ids.length || sel.course_ids.includes(c.id));
                          if (avail[0]) setBookCourse(String(avail[0].id));
                        }
                      }}
                    >
                      <option value="mentor_chat">Mentor chat (in-app video, audio &amp; chat)</option>
                      <option value="live_interview">Live coding interview (interviewer watches you code live)</option>
                    </select>
                  </label>
                  <label className="field"><span>Course {sessionType === "live_interview" ? "(exam topic)" : "(optional)"}</span>
                    <select value={bookCourse} onChange={(e) => setBookCourse(e.target.value)}>
                      {sessionType !== "live_interview" && <option value="">General</option>}
                      {(courses.data || []).filter((c) => !sel.course_ids.length || sel.course_ids.includes(c.id)).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                  </label>
                  <label className="field"><span>{sessionType === "live_interview" ? "Focus or notes (optional)" : "What do you want help with?"}</span><input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. dynamic programming, SQL joins" /></label>
                  <Alert kind={msg.kind}>{msg.text}</Alert>
                  <button className="primary" onClick={book}>Confirm booking</button>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </>
  );
}
