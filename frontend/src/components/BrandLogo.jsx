import { Link, useLocation } from "react-router-dom";

/**
 * Clickable sanctuary pine + horizon emblem logo used across every navbar.
 * Clicking always navigates back to the SPA homepage ("/") and scrolls to top.
 */
export default function BrandLogo({ badge = "", compact = false, className = "" }) {
  const location = useLocation();

  function handleClick() {
    if (location.pathname === "/") {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  return (
    <Link
      to="/"
      onClick={handleClick}
      className={"brand-logo" + (compact ? " compact" : "") + (className ? " " + className : "")}
      title="Return to Interview Studio Home"
    >
      <span className="brand-emblem" aria-hidden="true">
        <svg width="24" height="24" viewBox="0 0 28 28" fill="none">
          {/* Horizon arch */}
          <path d="M4 21.5h20" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          {/* Hand-inked pine tree */}
          <path
            d="M14 4.5L9.2 11h2.4L7.8 16h3.2L8.4 20.5h11.2L17 16h3.2l-3.8-5h2.4L14 4.5z"
            fill="var(--brand)"
            fillOpacity="0.18"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinejoin="round"
          />
          <path d="M14 17.5v4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          {/* Tiny sun/star dot */}
          <circle cx="21.5" cy="7.5" r="2.2" fill="var(--brand)" />
        </svg>
      </span>
      <span className="brand-text">
        <span className="brand-name">Interview Studio</span>
        {badge && <span className="brand-badge">{badge}</span>}
      </span>
    </Link>
  );
}
