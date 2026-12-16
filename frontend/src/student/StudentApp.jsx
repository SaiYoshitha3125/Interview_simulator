import { useEffect, useMemo, useState } from "react";
import { NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import CommandPalette, { CommandButton } from "../components/CommandPalette.jsx";
import { SkeletonCards } from "../components/Effects.jsx";
import { ThemeToggle } from "../theme.jsx";
import Dashboard from "./Dashboard.jsx";
import Meetings from "./Meetings.jsx";
import Mentors from "./Mentors.jsx";
import MentorRoom from "../pages/MentorRoom.jsx";
import PeerMock from "./PeerMock.jsx";
import Results from "./Results.jsx";

export default function StudentApp() {
  const nav = useNavigate();
  const [me, setMe] = useState(null);
  const logout = () => { localStorage.removeItem("student_token"); localStorage.removeItem("student_name"); nav("/"); };

  useEffect(() => {
    if (!localStorage.getItem("student_token")) { nav("/"); return undefined; }
    api.student.me().then(setMe).catch(() => {});
    window.addEventListener("student-expired", logout);
    return () => window.removeEventListener("student-expired", logout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cmdActions = useMemo(() => [
    { label: "Dashboard & Courses", group: "Student", icon: "dashboard", to: "/student" },
    { label: "Peer Mock Interviews", group: "Student", icon: "video", to: "/student/peer" },
    { label: "Book a 1-on-1 Mentor", group: "Student", icon: "mentors", to: "/student/mentors" },
    { label: "My Meetings & Live Rooms", group: "Student", icon: "bookings", to: "/student/meetings" },
    { label: "My Exam Results & Reports", group: "Student", icon: "reports", to: "/student/results" },
  ], []);

  if (!me) return <div className="page"><SkeletonCards count={3} /></div>;
  const links = [["", "Dashboard"], ["peer", "Peer mock"], ["mentors", "Book a mentor"], ["meetings", "My meetings"], ["results", "My results"]];

  return (
    <>
      <CommandPalette actions={cmdActions} />
      <header className="topnav">
        <BrandLogo badge="Student" compact />
        <nav className="topnav-links" aria-label="Student navigation">
          {links.map(([to, l]) => <NavLink key={to} to={"/student/" + to} end={to === ""} className={({ isActive }) => "nav" + (isActive ? " active" : "")}>{l}</NavLink>)}
        </nav>
        <span className="spacer" />
        <CommandButton />
        <span className="tag open">{me.name}</span>
        <ThemeToggle />
        <button className="ghost" onClick={logout}>Sign out</button>
      </header>
      <main className="page">
        <Routes>
          <Route index element={<Dashboard me={me} />} />
          <Route path="peer" element={<PeerMock me={me} />} />
          <Route path="mentors" element={<Mentors />} />
          <Route path="meetings" element={<Meetings />} />
          <Route path="room/:id" element={<MentorRoom mode="student" />} />
          <Route path="results" element={<Results />} />
          <Route path="*" element={<Navigate to="/student" replace />} />
        </Routes>
      </main>
    </>
  );
}
