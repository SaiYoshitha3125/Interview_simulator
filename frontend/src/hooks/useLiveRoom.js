import { useCallback, useEffect, useRef, useState } from "react";
import { wsUrl } from "../api.js";

const ICE_CONFIG = {
  iceServers: [
    { urls: "stun:stun.l.google.com:19302" },
    { urls: "stun:stun1.l.google.com:19302" },
  ],
};

/**
 * Shared real-time hook for interview sessions and mentor rooms:
 * - WebSocket presence, live code sync, live test runs, and live chat
 * - Native in-app WebRTC video/audio + screen sharing with Perfect Negotiation
 */
export function useLiveRoom({
  kind = "session",          // "session" | "booking"
  id,
  role = "candidate",        // "candidate" | "interviewer"
  authParams = {},
  enabled = true,
  onSessionUpdate,
}) {
  const [connected, setConnected] = useState(false);
  const [myPeerId, setMyPeerId] = useState(null);
  const [participants, setParticipants] = useState([]);
  const [messages, setMessages] = useState([]);
  const [liveCode, setLiveCode] = useState(null);
  const [lastRun, setLastRun] = useState(null);
  const [typingAt, setTypingAt] = useState(0);
  const [whiteboardOps, setWhiteboardOps] = useState([]);

  // WebRTC call state
  const [inCall, setInCall] = useState(false);
  const [localStream, setLocalStream] = useState(null);
  const [remoteStreams, setRemoteStreams] = useState([]);
  const [mediaState, setMediaState] = useState({ audio: false, video: false, screen: false });
  const [callError, setCallError] = useState("");
  const [callNotice, setCallNotice] = useState("");

  const wsRef = useRef(null);
  const myPeerIdRef = useRef(null);
  const participantsRef = useRef([]);
  const inCallRef = useRef(false);
  const localStreamRef = useRef(null);
  const cameraTrackRef = useRef(null);
  const screenTrackRef = useRef(null);
  const mediaStateRef = useRef({ audio: false, video: false, screen: false });
  const pcsRef = useRef(new Map()); // peerId -> { pc, polite, makingOffer, ignoreOffer, pendingIce, stream }
  const onSessionUpdateRef = useRef(onSessionUpdate);
  const codeTimerRef = useRef(null);
  const pendingCodeRef = useRef(null);

  onSessionUpdateRef.current = onSessionUpdate;

  const wsSend = useCallback((payload) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }, []);

  const syncRemoteState = useCallback(() => {
    const byId = new Map(participantsRef.current.map((p) => [p.peer_id, p]));
    const list = [];
    pcsRef.current.forEach((entry, pid) => {
      const info = byId.get(pid) || { peer_id: pid, name: entry.name || "Participant", role: entry.role || "peer", media_state: {} };
      list.push({
        peer_id: pid,
        name: info.name,
        role: info.role,
        media_state: info.media_state || {},
        stream: entry.stream,
        connectionState: entry.pc.connectionState || entry.pc.iceConnectionState || "connecting",
      });
    });
    setRemoteStreams(list);
  }, []);

  const closePeer = useCallback((remoteId) => {
    const entry = pcsRef.current.get(remoteId);
    if (!entry) return;
    try {
      entry.pc.onicecandidate = null;
      entry.pc.ontrack = null;
      entry.pc.onnegotiationneeded = null;
      entry.pc.onconnectionstatechange = null;
      entry.pc.close();
    } catch { /* ignore */ }
    pcsRef.current.delete(remoteId);
    syncRemoteState();
  }, [syncRemoteState]);

  const ensurePeer = useCallback((remoteId, meta = {}) => {
    let entry = pcsRef.current.get(remoteId);
    if (entry) return entry;
    const pc = new RTCPeerConnection(ICE_CONFIG);
    const stream = new MediaStream();
    const myId = myPeerIdRef.current || "";
    entry = {
      pc,
      polite: myId < remoteId,
      makingOffer: false,
      ignoreOffer: false,
      pendingIce: [],
      stream,
      name: meta.name || "Participant",
      role: meta.role || "peer",
    };
    pcsRef.current.set(remoteId, entry);

    const local = localStreamRef.current;
    if (local) {
      local.getTracks().forEach((track) => pc.addTrack(track, local));
    } else {
      // Allow receiving remote audio/video even in listen-only mode
      try {
        pc.addTransceiver("audio", { direction: "recvonly" });
        pc.addTransceiver("video", { direction: "recvonly" });
      } catch { /* ignore */ }
    }

    pc.onicecandidate = (e) => {
      if (e.candidate) {
        wsSend({ type: "rtc_ice", to: remoteId, data: e.candidate.toJSON ? e.candidate.toJSON() : e.candidate });
      }
    };

    pc.ontrack = (e) => {
      const incoming = e.streams && e.streams[0];
      if (incoming) {
        incoming.getTracks().forEach((t) => {
          if (!entry.stream.getTracks().some((x) => x.id === t.id)) entry.stream.addTrack(t);
        });
      } else if (e.track) {
        if (!entry.stream.getTracks().some((x) => x.id === e.track.id)) entry.stream.addTrack(e.track);
      }
      // Clone MediaStream reference so React video elements refresh reliably
      entry.stream = new MediaStream(entry.stream.getTracks());
      syncRemoteState();
    };

    pc.onnegotiationneeded = async () => {
      if (!inCallRef.current) return;
      try {
        entry.makingOffer = true;
        await pc.setLocalDescription();
        wsSend({ type: "rtc_offer", to: remoteId, data: pc.localDescription });
      } catch { /* ignore */ } finally {
        entry.makingOffer = false;
      }
    };

    pc.onconnectionstatechange = () => {
      syncRemoteState();
      if (pc.connectionState === "failed") {
        try { pc.restartIce(); } catch { /* ignore */ }
      }
    };

    syncRemoteState();
    return entry;
  }, [syncRemoteState, wsSend]);

  const handleSignal = useCallback(async (msg) => {
    const remoteId = msg.from;
    if (!remoteId || remoteId === myPeerIdRef.current) return;

    if (msg.type === "call_join") {
      if (inCallRef.current) {
        ensurePeer(remoteId, { name: msg.name, role: msg.role });
      }
      return;
    }

    if (msg.type === "call_leave" || msg.type === "peer_left") {
      closePeer(remoteId);
      return;
    }

    if (!inCallRef.current) return;

    const entry = ensurePeer(remoteId, { name: msg.name, role: msg.role });
    const { pc } = entry;

    if (msg.type === "rtc_offer" || msg.type === "rtc_answer") {
      const desc = msg.data;
      if (!desc) return;
      try {
        const offerCollision = desc.type === "offer" && (entry.makingOffer || pc.signalingState !== "stable");
        entry.ignoreOffer = !entry.polite && offerCollision;
        if (entry.ignoreOffer) return;

        await pc.setRemoteDescription(new RTCSessionDescription(desc));
        while (entry.pendingIce.length) {
          const cand = entry.pendingIce.shift();
          try { await pc.addIceCandidate(new RTCIceCandidate(cand)); } catch { /* ignore */ }
        }
        if (desc.type === "offer") {
          await pc.setLocalDescription();
          wsSend({ type: "rtc_answer", to: remoteId, data: pc.localDescription });
        }
      } catch { /* ignore */ }
    } else if (msg.type === "rtc_ice") {
      const cand = msg.data;
      if (!cand) return;
      try {
        if (pc.remoteDescription && pc.remoteDescription.type) {
          await pc.addIceCandidate(new RTCIceCandidate(cand));
        } else {
          entry.pendingIce.push(cand);
        }
      } catch {
        if (!entry.ignoreOffer) { /* ignore transient ICE errors */ }
      }
    }
  }, [closePeer, ensurePeer, wsSend]);

  const leaveCall = useCallback(() => {
    if (inCallRef.current) {
      wsSend({ type: "call_leave" });
    }
    inCallRef.current = false;
    setInCall(false);
    Array.from(pcsRef.current.keys()).forEach((pid) => closePeer(pid));
    if (screenTrackRef.current) {
      try { screenTrackRef.current.stop(); } catch { /* ignore */ }
      screenTrackRef.current = null;
    }
    if (cameraTrackRef.current) {
      try { cameraTrackRef.current.stop(); } catch { /* ignore */ }
      cameraTrackRef.current = null;
    }
    if (localStreamRef.current) {
      localStreamRef.current.getTracks().forEach((t) => { try { t.stop(); } catch { /* ignore */ } });
      localStreamRef.current = null;
    }
    setLocalStream(null);
    const off = { audio: false, video: false, screen: false };
    mediaStateRef.current = off;
    setMediaState(off);
    setCallNotice("");
  }, [closePeer, wsSend]);

  const joinCall = useCallback(async ({ audio = true, video = true } = {}) => {
    setCallError("");
    setCallNotice("");
    let stream = null;
    let hasAudio = false;
    let hasVideo = false;

    if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio, video });
        hasAudio = stream.getAudioTracks().length > 0 && audio;
        hasVideo = stream.getVideoTracks().length > 0 && video;
      } catch (err1) {
        if (video && audio) {
          try {
            stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
            hasAudio = stream.getAudioTracks().length > 0;
            hasVideo = false;
            setCallNotice("Camera unavailable — joined with audio only.");
          } catch (err2) {
            setCallNotice("Mic/camera unavailable — joined in listen-only mode (" + (err2.message || err1.message) + ").");
          }
        } else {
          setCallNotice("Mic unavailable — joined in listen-only mode (" + err1.message + ").");
        }
      }
    } else {
      setCallNotice("Browser media devices require HTTPS or localhost — joined in listen-only mode.");
    }

    localStreamRef.current = stream;
    cameraTrackRef.current = stream?.getVideoTracks()?.[0] || null;
    setLocalStream(stream);
    inCallRef.current = true;
    setInCall(true);

    const ms = { audio: hasAudio, video: hasVideo, screen: false };
    mediaStateRef.current = ms;
    setMediaState(ms);

    wsSend({ type: "call_join", media_state: ms });

    // Connect to any peers already in the call
    participantsRef.current.forEach((p) => {
      if (p.in_call && p.peer_id !== myPeerIdRef.current) {
        ensurePeer(p.peer_id, { name: p.name, role: p.role });
      }
    });
  }, [ensurePeer, wsSend]);

  const toggleAudio = useCallback(() => {
    const stream = localStreamRef.current;
    if (!stream) return;
    const tracks = stream.getAudioTracks();
    if (!tracks.length) return;
    const next = !mediaStateRef.current.audio;
    tracks.forEach((t) => { t.enabled = next; });
    const ms = { ...mediaStateRef.current, audio: next };
    mediaStateRef.current = ms;
    setMediaState(ms);
    wsSend({ type: "media_state", media_state: ms });
  }, [wsSend]);

  const toggleVideo = useCallback(() => {
    const stream = localStreamRef.current;
    if (!stream) return;
    const tracks = stream.getVideoTracks();
    if (!tracks.length) return;
    const next = !mediaStateRef.current.video;
    tracks.forEach((t) => { t.enabled = next; });
    const ms = { ...mediaStateRef.current, video: next };
    mediaStateRef.current = ms;
    setMediaState(ms);
    wsSend({ type: "media_state", media_state: ms });
  }, [wsSend]);

  const stopScreenShare = useCallback(async () => {
    if (screenTrackRef.current) {
      try { screenTrackRef.current.stop(); } catch { /* ignore */ }
      screenTrackRef.current = null;
    }
    const cam = cameraTrackRef.current;
    pcsRef.current.forEach(({ pc }) => {
      const sender = pc.getSenders().find((s) => s.track && s.track.kind === "video");
      if (sender) {
        sender.replaceTrack(cam || null).catch(() => {});
      }
    });
    if (localStreamRef.current) {
      const audioTracks = localStreamRef.current.getAudioTracks();
      const rebuilt = new MediaStream([...audioTracks, ...(cam ? [cam] : [])]);
      localStreamRef.current = rebuilt;
      setLocalStream(rebuilt);
    }
    const ms = { ...mediaStateRef.current, screen: false, video: Boolean(cam && cam.enabled) };
    mediaStateRef.current = ms;
    setMediaState(ms);
    wsSend({ type: "media_state", media_state: ms });
  }, [wsSend]);

  const toggleScreenShare = useCallback(async () => {
    if (!inCallRef.current) return;
    if (mediaStateRef.current.screen) {
      await stopScreenShare();
      return;
    }
    if (!navigator.mediaDevices?.getDisplayMedia) {
      setCallError("Screen sharing is not supported in this browser.");
      return;
    }
    try {
      const display = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      const track = display.getVideoTracks()[0];
      if (!track) return;
      screenTrackRef.current = track;
      track.onended = () => { stopScreenShare(); };

      const audioTracks = localStreamRef.current ? localStreamRef.current.getAudioTracks() : [];
      const rebuilt = new MediaStream([...audioTracks, track]);
      localStreamRef.current = rebuilt;
      setLocalStream(rebuilt);

      pcsRef.current.forEach(({ pc }) => {
        const sender = pc.getSenders().find((s) => s.track && s.track.kind === "video");
        if (sender) {
          sender.replaceTrack(track).catch(() => {});
        } else {
          pc.addTrack(track, rebuilt);
        }
      });

      const ms = { ...mediaStateRef.current, screen: true, video: true };
      mediaStateRef.current = ms;
      setMediaState(ms);
      wsSend({ type: "media_state", media_state: ms });
    } catch (e) {
      if (e.name !== "NotAllowedError") setCallError(e.message || "Could not share screen.");
    }
  }, [stopScreenShare, wsSend]);

  // WebSocket lifecycle with auto-reconnect
  const authKey = JSON.stringify(authParams || {});
  useEffect(() => {
    if (!enabled || !id) return undefined;
    let disposed = false;
    let reconnectTimer = null;
    let pingTimer = null;

    const path = kind === "booking" ? `/api/ws/bookings/${id}` : `/api/ws/sessions/${id}`;
    const url = wsUrl(path, JSON.parse(authKey));

    function connect() {
      if (disposed) return;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (disposed) { ws.close(); return; }
        setConnected(true);
        pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
        }, 25000);
      };

      ws.onmessage = (ev) => {
        let msg;
        try { msg = JSON.parse(ev.data); } catch { return; }
        const t = msg.type;
        if (t === "init") {
          myPeerIdRef.current = msg.peer_id;
          setMyPeerId(msg.peer_id);
          participantsRef.current = msg.participants || [];
          setParticipants(msg.participants || []);
          if (Array.isArray(msg.chat)) setMessages(msg.chat);
          if (msg.live_code) {
            setLiveCode(msg.live_code);
            if (msg.live_code.last_run) setLastRun(msg.live_code.last_run);
          }
          if (Array.isArray(msg.whiteboard)) setWhiteboardOps(msg.whiteboard);
          // If reconnected while still in a call, re-announce call_join
          if (inCallRef.current) {
            ws.send(JSON.stringify({ type: "call_join", media_state: mediaStateRef.current }));
          }
        } else if (t === "whiteboard_op" && msg.op) {
          setWhiteboardOps((prev) => [...prev, msg.op]);
        } else if (t === "whiteboard_sync" && Array.isArray(msg.ops)) {
          setWhiteboardOps(msg.ops);
        } else if (t === "presence") {
          participantsRef.current = msg.participants || [];
          setParticipants(msg.participants || []);
          syncRemoteState();
        } else if (t === "chat_message" && msg.message) {
          setMessages((prev) => (prev.some((m) => m.id === msg.message.id) ? prev : [...prev, msg.message]));
        } else if (t === "code_update") {
          setLiveCode((prev) => ({
            ...(prev || {}),
            question_id: msg.question_id,
            code: msg.code,
            cursor_line: msg.cursor_line,
            cursor_col: msg.cursor_col,
            updated_at: msg.updated_at,
          }));
          setTypingAt(Date.now());
        } else if (t === "run_result") {
          setLastRun(msg.run);
        } else if (t === "session_update") {
          onSessionUpdateRef.current?.(msg);
        } else if (t === "media_state") {
          syncRemoteState();
        } else if (["call_join", "call_leave", "peer_left", "rtc_offer", "rtc_answer", "rtc_ice"].includes(t)) {
          handleSignal(msg);
        }
      };

      ws.onclose = (ev) => {
        setConnected(false);
        if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
        if (!disposed && ev.code !== 4401 && ev.code !== 4404) {
          reconnectTimer = setTimeout(connect, 2000);
        }
      };

      ws.onerror = () => {
        try { ws.close(); } catch { /* ignore */ }
      };
    }

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (pingTimer) clearInterval(pingTimer);
      if (codeTimerRef.current) clearTimeout(codeTimerRef.current);
      leaveCall();
      if (wsRef.current) {
        try { wsRef.current.close(); } catch { /* ignore */ }
        wsRef.current = null;
      }
    };
  }, [authKey, enabled, handleSignal, id, kind, leaveCall, syncRemoteState]);

  const sendChat = useCallback((text) => {
    const clean = String(text || "").trim();
    if (!clean) return false;
    return wsSend({ type: "chat_message", text: clean });
  }, [wsSend]);

  const sendCode = useCallback((payload, immediate = false) => {
    if (role !== "candidate") return;
    pendingCodeRef.current = payload;
    const flush = () => {
      codeTimerRef.current = null;
      const p = pendingCodeRef.current;
      if (!p) return;
      pendingCodeRef.current = null;
      wsSend({ type: "code_update", ...p, persist: immediate });
    };
    if (immediate) {
      if (codeTimerRef.current) { clearTimeout(codeTimerRef.current); codeTimerRef.current = null; }
      flush();
    } else if (!codeTimerRef.current) {
      codeTimerRef.current = setTimeout(flush, 150);
    }
  }, [role, wsSend]);

  const sendWhiteboardOp = useCallback((op) => {
    setWhiteboardOps((prev) => [...prev, op]);
    return wsSend({ type: "whiteboard_op", op });
  }, [wsSend]);

  const undoWhiteboard = useCallback(() => {
    setWhiteboardOps((prev) => prev.slice(0, -1));
    return wsSend({ type: "whiteboard_undo" });
  }, [wsSend]);

  const clearWhiteboard = useCallback(() => {
    setWhiteboardOps([]);
    return wsSend({ type: "whiteboard_clear" });
  }, [wsSend]);

  const otherPeers = participants.filter((p) => p.peer_id !== myPeerId);
  const remoteInCall = otherPeers.filter((p) => p.in_call);

  return {
    connected,
    myPeerId,
    participants,
    otherPeers,
    remoteInCall,
    messages,
    sendChat,
    liveCode,
    sendCode,
    lastRun,
    typingAt,
    whiteboardOps,
    sendWhiteboardOp,
    undoWhiteboard,
    clearWhiteboard,
    // WebRTC call
    inCall,
    localStream,
    remoteStreams,
    mediaState,
    callError,
    callNotice,
    joinCall,
    leaveCall,
    toggleAudio,
    toggleVideo,
    toggleScreenShare,
  };
}
