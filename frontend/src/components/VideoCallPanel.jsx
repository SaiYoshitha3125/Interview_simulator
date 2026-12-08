import { useEffect, useRef, useState } from "react";

function MediaTile({ stream, label, roleLabel, muted = false, mediaState = {}, connectionState = "" }) {
  const videoRef = useRef(null);
  const hasVideo = Boolean(stream && stream.getVideoTracks().some((t) => t.readyState === "live" && t.enabled !== false) && (mediaState.video !== false || mediaState.screen));

  useEffect(() => {
    const el = videoRef.current;
    if (!el) return;
    if (stream) {
      el.srcObject = stream;
      el.play().catch(() => {});
    } else {
      el.srcObject = null;
    }
  }, [stream, hasVideo]);

  return (
    <div className={"video-tile" + (hasVideo ? "" : " audio-only")}>
      <video ref={videoRef} autoPlay playsInline muted={muted} style={{ display: hasVideo ? "block" : "none" }} />
      {!hasVideo && (
        <div className="video-avatar">
          <span>{(label || "?").slice(0, 1).toUpperCase()}</span>
          <small className="muted">{mediaState.audio ? "Audio active" : "Camera off"}</small>
        </div>
      )}
      <div className="video-overlay">
        <span className="video-name">
          {label} {roleLabel ? <small className="muted">({roleLabel})</small> : null}
        </span>
        <span className="video-badges">
          {mediaState.screen && <span className="vbadge on">Screen</span>}
          <span className={"vbadge " + (mediaState.audio ? "on" : "off")}>{mediaState.audio ? "Mic" : "Muted"}</span>
          {connectionState && connectionState !== "connected" && (
            <span className="vbadge">{connectionState}</span>
          )}
        </span>
      </div>
    </div>
  );
}

export default function VideoCallPanel({ room, selfLabel = "You", compact = false }) {
  const [expanded, setExpanded] = useState(false);
  const {
    connected,
    inCall,
    localStream,
    remoteStreams,
    remoteInCall,
    mediaState,
    callError,
    callNotice,
    joinCall,
    leaveCall,
    toggleAudio,
    toggleVideo,
    toggleScreenShare,
  } = room;

  return (
    <div className={"call-panel" + (compact ? " compact" : "") + (expanded ? " expanded" : "")}>
      <div className="row between call-head">
        <strong>
          <span className={"dot " + (inCall ? "live" : connected ? "online" : "offline")} />
          {" "}Video &amp; Audio
        </strong>
        <div className="row" style={{ gap: 6 }}>
          {inCall && compact && (
            <button type="button" className="ghost small-btn" onClick={() => setExpanded((x) => !x)}>
              {expanded ? "Shrink" : "Expand"}
            </button>
          )}
          {!inCall && remoteInCall.length > 0 && (
            <span className="tag active">{remoteInCall.length} in call</span>
          )}
        </div>
      </div>

      {!inCall ? (
        <div className="call-idle">
          <p className="muted" style={{ margin: "0 0 8px", fontSize: ".86em" }}>
            {remoteInCall.length > 0
              ? `${remoteInCall.map((p) => p.name).join(", ")} is in the call. Join right here inside the site.`
              : "Start an in-app video or audio call directly inside this room."}
          </p>
          <div className="row" style={{ gap: 6 }}>
            <button type="button" className="primary small-btn" disabled={!connected} onClick={() => joinCall({ audio: true, video: true })}>
              Join video &amp; audio
            </button>
            <button type="button" className="small-btn" disabled={!connected} onClick={() => joinCall({ audio: true, video: false })}>
              Audio only
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className={"video-grid" + (remoteStreams.length > 0 ? " has-remote" : "")}>
            {remoteStreams.map((r) => (
              <MediaTile
                key={r.peer_id}
                stream={r.stream}
                label={r.name}
                roleLabel={r.role === "interviewer" ? "Interviewer" : "Candidate"}
                mediaState={r.media_state}
                connectionState={r.connectionState}
              />
            ))}
            {remoteStreams.length === 0 && (
              <div className="video-tile waiting-tile">
                <div className="video-avatar">
                  <small className="muted">Waiting for the other participant to join the call…</small>
                </div>
              </div>
            )}
            <MediaTile
              stream={localStream}
              label={selfLabel}
              roleLabel="You"
              muted
              mediaState={mediaState}
            />
          </div>

          <div className="call-controls">
            <button
              type="button"
              className={"small-btn" + (mediaState.audio ? "" : " muted-btn")}
              onClick={toggleAudio}
              disabled={!localStream || localStream.getAudioTracks().length === 0}
              title="Toggle microphone"
            >
              {mediaState.audio ? "Mic on" : "Mic off"}
            </button>
            <button
              type="button"
              className={"small-btn" + (mediaState.video ? "" : " muted-btn")}
              onClick={toggleVideo}
              disabled={!localStream || localStream.getVideoTracks().length === 0 || mediaState.screen}
              title="Toggle camera"
            >
              {mediaState.video ? "Cam on" : "Cam off"}
            </button>
            <button
              type="button"
              className={"small-btn" + (mediaState.screen ? " primary" : "")}
              onClick={toggleScreenShare}
              title="Share screen"
            >
              {mediaState.screen ? "Stop share" : "Share screen"}
            </button>
            <button type="button" className="small-btn danger" onClick={leaveCall}>
              Leave call
            </button>
          </div>
        </>
      )}

      {callNotice && <small className="muted call-note">{callNotice}</small>}
      {callError && <div className="alert" style={{ margin: "6px 0 0", padding: "6px 10px", fontSize: ".85em" }}>{callError}</div>}
    </div>
  );
}
