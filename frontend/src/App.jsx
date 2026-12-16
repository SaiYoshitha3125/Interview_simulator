import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ToastProvider } from "./components/Effects.jsx";
import Landing from "./pages/Landing.jsx";
import Interview from "./pages/Interview.jsx";
import LiveLobby from "./pages/LiveLobby.jsx";
import Report from "./pages/Report.jsx";
import VerifyCertificate from "./pages/VerifyCertificate.jsx";
import AdminApp from "./admin/AdminApp.jsx";
import MentorApp from "./mentor/MentorApp.jsx";
import StudentApp from "./student/StudentApp.jsx";

function ScrollToTopOnRoute() {
  const { pathname, hash } = useLocation();
  useEffect(() => {
    if (!hash) window.scrollTo({ top: 0, behavior: "instant" });
  }, [pathname, hash]);
  return null;
}

export default function App() {
  const { pathname } = useLocation();
  const topSegment = pathname.split("/")[1] || "home";

  return (
    <ToastProvider>
      <ScrollToTopOnRoute />
      <div key={topSegment} className="spa-view">
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/i/:code" element={<Landing />} />
          <Route path="/live/:code" element={<LiveLobby />} />
          <Route path="/verify/:id" element={<VerifyCertificate />} />
          <Route path="/interview/:id" element={<Interview />} />
          <Route path="/report/:id" element={<Report />} />
          <Route path="/student/*" element={<StudentApp />} />
          <Route path="/mentor/*" element={<MentorApp />} />
          <Route path="/admin/*" element={<AdminApp />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </ToastProvider>
  );
}
