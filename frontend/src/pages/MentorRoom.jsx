import { useMemo } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import LiveChatPanel from "../components/LiveChatPanel.jsx";
import { Alert, fmtDate, useLoad } from "../components/ui.jsx";
import VideoCallPanel from "../components/VideoCallPanel.jsx";
import { useLiveRoom } from "../hooks/useLiveRoom.js";

export default function MentorRoom({ mode = "student" }) {
  const { id } = useParams();
  const isAdmin = mode === "admin";
  const { data: booking, error } = useLoad(
    () => (isAdmin ? api.admin.get("/bookings/" + id) : api.student.booking(id)),
    [id, isAdmin]
  );

  const authParams = useMemo(() => (
    isAdmin
      ? { admin_token: localStorage.getItem("admin_token") || "" }
      : { student_token: localStorage.getItem("student_token") || "" }
  ), [isAdmin]);

  const room = useLiveRoom({
    kind: "booking",
    id,
    role: isAdmin ? "interviewer" : "candidate",
    authParams,
    enabled: Boolean(booking && booking.status !== "cancelled"),
  });

  const backTo = isAdmin ? "/admin/bookings" : "/student/meetings";
  if (!booking) return <div className="page"><Link to={backTo}>← Back</Link><Alert>{error}</Alert>{!error && <p className="muted">Loading room…</p>}</div>;

  const selfLabel = isAdmin ? (booking.mentor_name || "Mentor") : (localStorage.getItem("student_name") || "Student");
  const otherOnline = room.otherPeers.length > 0;

  return (
    <div className="page wide-page">
      <div className="row between">
        <div>
          <Link to={backTo}>← {isAdmin ? "Bookings" : "My meetings"}</Link>
          <h1 style={{ marginTop: 6 }}>
            In-app mentor room: {isAdmin ? booking.student_name : booking.mentor_name}
          </h1>
          <p className="muted" style={{ margin: 0 }}>
            {fmtDate(booking.start_at)} · {booking.duration_min} min
            {booking.course ? ` · ${booking.course}` : ""}
            {booking.topic ? ` · ${booking.topic}` : ""}
          </p>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <span className={"presence-pill " + (otherOnline ? "online" : "")}>
            <span className={"dot " + (otherOnline ? "live" : "offline")} />
            {otherOnline ? `${room.otherPeers[0].name} online` : "Waiting for other participant"}
          </span>
          {booking.meeting_link && !booking.meeting_link.startsWith("https://meet.jit.si/") && (
            <a className="button" href={booking.meeting_link} target="_blank" rel="noreferrer">External link</a>
          )}
        </div>
      </div>

      <div className="mentor-room-grid">
        <div className="card" style={{ margin: 0 }}>
          <VideoCallPanel room={room} selfLabel={selfLabel} />
        </div>
        <div className="card live-chat-card" style={{ margin: 0 }}>
          <div className="row between" style={{ marginBottom: 6 }}>
            <h3 style={{ margin: 0 }}>Session chat</h3>
            <small className="muted">{room.connected ? "Connected" : "Connecting…"}</small>
          </div>
          <LiveChatPanel
            messages={room.messages}
            onSend={room.sendChat}
            selfRole={isAdmin ? "interviewer" : "candidate"}
            disabled={!room.connected}
            placeholder="Share notes, links, or questions…"
          />
        </div>
      </div>
    </div>
  );
}
