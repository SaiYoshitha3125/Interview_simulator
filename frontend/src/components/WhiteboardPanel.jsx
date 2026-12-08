import { useEffect, useRef, useState } from "react";
import { useColors } from "../theme.jsx";

function drawOp(ctx, op) {
  ctx.strokeStyle = op.color || "#D3A16E";
  ctx.fillStyle = op.color || "#D3A16E";
  ctx.lineWidth = op.width || 2.2;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  if (op.tool === "pen" && op.points?.length > 1) {
    ctx.beginPath();
    ctx.moveTo(op.points[0][0], op.points[0][1]);
    for (let i = 1; i < op.points.length; i++) ctx.lineTo(op.points[i][0], op.points[i][1]);
    ctx.stroke();
  } else if (op.tool === "box") {
    ctx.strokeRect(op.x1, op.y1, op.x2 - op.x1, op.y2 - op.y1);
  } else if (op.tool === "arrow") {
    ctx.beginPath();
    ctx.moveTo(op.x1, op.y1);
    ctx.lineTo(op.x2, op.y2);
    ctx.stroke();
    const ang = Math.atan2(op.y2 - op.y1, op.x2 - op.x1);
    const len = 10;
    ctx.beginPath();
    ctx.moveTo(op.x2, op.y2);
    ctx.lineTo(op.x2 - len * Math.cos(ang - 0.45), op.y2 - len * Math.sin(ang - 0.45));
    ctx.lineTo(op.x2 - len * Math.cos(ang + 0.45), op.y2 - len * Math.sin(ang + 0.45));
    ctx.closePath();
    ctx.fill();
  } else if (op.tool === "text" && op.text) {
    ctx.font = "600 13px 'Plus Jakarta Sans', system-ui, sans-serif";
    ctx.fillText(op.text, op.x1, op.y1);
  }
}

export default function WhiteboardPanel({ room, height = 270 }) {
  const canvasRef = useRef(null);
  const colors = useColors();
  const [tool, setTool] = useState("pen"); // pen | box | arrow | text
  const [color, setColor] = useState(colors.brand || "#D3A16E");
  const [textDraft, setTextDraft] = useState(null); // { x, y, value }
  const draftRef = useRef(null);
  const ops = room?.whiteboardOps || [];

  useEffect(() => {
    setColor(colors.brand || "#D3A16E");
  }, [colors.brand]);

  const redraw = (preview = null) => {
    const cv = canvasRef.current;
    if (!cv) return;
    const ctx = cv.getContext("2d");
    ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.fillStyle = colors.grid || "#666";
    ctx.globalAlpha = 0.25;
    for (let x = 20; x < cv.width; x += 24) {
      for (let y = 20; y < cv.height; y += 24) ctx.fillRect(x, y, 1.5, 1.5);
    }
    ctx.globalAlpha = 1;
    for (const op of ops) drawOp(ctx, op);
    if (preview) drawOp(ctx, preview);
  };

  useEffect(() => { redraw(); }, [ops, colors.grid, colors.theme]);

  const pt = (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    const scaleX = canvasRef.current.width / rect.width;
    const scaleY = canvasRef.current.height / rect.height;
    return [Math.round((e.clientX - rect.left) * scaleX), Math.round((e.clientY - rect.top) * scaleY)];
  };

  const commitText = () => {
    if (textDraft && textDraft.value.trim()) {
      room?.sendWhiteboardOp({ tool: "text", x1: textDraft.x, y1: textDraft.y, text: textDraft.value.trim(), color });
    }
    setTextDraft(null);
  };

  const onDown = (e) => {
    const [x, y] = pt(e);
    if (tool === "text") {
      setTextDraft({ x, y, value: "" });
      return;
    }
    draftRef.current = tool === "pen"
      ? { tool: "pen", points: [[x, y]], color, width: 2.2 }
      : { tool, x1: x, y1: y, x2: x, y2: y, color, width: 2.2 };
  };

  const onMove = (e) => {
    if (!draftRef.current) return;
    const [x, y] = pt(e);
    if (draftRef.current.tool === "pen") {
      draftRef.current.points.push([x, y]);
    } else {
      draftRef.current.x2 = x;
      draftRef.current.y2 = y;
    }
    redraw(draftRef.current);
  };

  const onUp = () => {
    if (!draftRef.current) return;
    const op = draftRef.current;
    draftRef.current = null;
    if (op.tool !== "pen" || op.points.length > 1) room?.sendWhiteboardOp(op);
    redraw();
  };

  const exportPng = () => {
    const url = canvasRef.current?.toDataURL("image/png");
    if (!url) return;
    Object.assign(document.createElement("a"), { href: url, download: "system-design-whiteboard.png" }).click();
  };

  return (
    <div className="wb-wrap">
      <div className="row between" style={{ marginBottom: 4 }}>
        <div className="row" style={{ gap: 4 }}>
          {[["pen", "✏ Draw"], ["box", "▭ Box"], ["arrow", "↗ Arrow"], ["text", "T Text"]].map(([k, lbl]) => (
            <button key={k} type="button" className={"small-btn" + (tool === k ? " primary" : "")} onClick={() => setTool(k)}>{lbl}</button>
          ))}
        </div>
        <div className="row" style={{ gap: 4 }}>
          <input type="color" value={color} onChange={(e) => setColor(e.target.value)} style={{ width: 28, height: 26, padding: 1 }} title="Stroke color" />
          <button type="button" className="small-btn" onClick={() => room?.undoWhiteboard()}>Undo</button>
          <button type="button" className="small-btn" onClick={() => room?.clearWhiteboard()}>Clear</button>
          <button type="button" className="small-btn" onClick={exportPng}>PNG</button>
        </div>
      </div>

      {textDraft && (
        <div className="row" style={{ gap: 6 }}>
          <input
            autoFocus
            value={textDraft.value}
            onChange={(e) => setTextDraft({ ...textDraft, value: e.target.value })}
            onKeyDown={(e) => { if (e.key === "Enter") commitText(); if (e.key === "Escape") setTextDraft(null); }}
            placeholder="Type label text and press Enter…"
            style={{ flex: 1, padding: "5px 9px", fontSize: ".86em" }}
          />
          <button type="button" className="primary small-btn" onClick={commitText}>Place</button>
          <button type="button" className="small-btn" onClick={() => setTextDraft(null)}>Cancel</button>
        </div>
      )}

      <canvas
        ref={canvasRef}
        width={680}
        height={Math.round(height * 1.4)}
        className="wb-canvas"
        style={{ height }}
        onMouseDown={onDown}
        onMouseMove={onMove}
        onMouseUp={onUp}
        onMouseLeave={onUp}
      />
      <small className="muted">Real-time shared canvas for system design diagrams, trees, and dry-run traces ({ops.length} strokes).</small>
    </div>
  );
}
