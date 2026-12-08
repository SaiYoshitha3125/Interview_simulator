"""Verified Skillset & Readiness PDF Certificate generator (ReportLab + embedded vector QR code)."""
import io
from typing import Any, Dict

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas


def generate_certificate_pdf(payload: Dict[str, Any], verify_url: str) -> bytes:
    """Render a landscape A4 PDF certificate with verified Ed25519 hashes and a scannable QR code."""
    buf = io.BytesIO()
    W, H = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(W, H))

    # Palette from user's uploaded images (Frosted Pine + Honey Tan)
    pine = colors.HexColor("#263D20")
    slate = colors.HexColor("#2E3A3A")
    mist = colors.HexColor("#EEF3F5")
    sage = colors.HexColor("#9DADA3")
    honey = colors.HexColor("#D3A16E")
    terra = colors.HexColor("#B55E28")
    muted = colors.HexColor("#5C6A73")

    # Background & double certificate frame
    c.setFillColor(mist)
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setStrokeColor(pine)
    c.setLineWidth(4)
    c.rect(24, 24, W - 48, H - 48, fill=0, stroke=1)
    c.setStrokeColor(honey)
    c.setLineWidth(1.5)
    c.rect(32, 32, W - 64, H - 64, fill=0, stroke=1)

    # Header band
    c.setFillColor(pine)
    c.rect(32, H - 118, W - 64, 86, fill=1, stroke=0)
    c.setFillColor(honey)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(54, H - 56, "ADAPTIVE TECHNICAL INTERVIEW SIMULATOR  ·  CRYPTOGRAPHICALLY VERIFIED CREDENTIAL")
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(54, H - 88, "Certificate of Verified Engineering Skillset")
    c.setFillColor(colors.HexColor("#CED9DD"))
    c.setFont("Helvetica", 10)
    c.drawString(54, H - 106, f"Session ID: {payload['session_id']}   |   Engine: {payload.get('engine', '1.0')}   |   Ed25519 Verified: {'VALID' if payload.get('verified') else 'UNVERIFIED'}")

    # Candidate name & course
    c.setFillColor(muted)
    c.setFont("Helvetica", 11)
    c.drawString(54, H - 150, "AWARDED TO")
    c.setFillColor(slate)
    c.setFont("Helvetica-Bold", 26)
    c.drawString(54, H - 180, str(payload.get("candidate_name") or "Candidate")[:48])
    c.setFillColor(muted)
    c.setFont("Helvetica", 12)
    course = payload.get("course_name") or "Technical Coding Assessment"
    ended = str(payload.get("ended_at") or "")[:10]
    c.drawString(54, H - 202, f"Track: {course}   ·   Completed: {ended}")

    # Score & Archetype summary cards
    cards = [
        ("OVERALL SCORE", f"{payload.get('score', 0)}%"),
        ("GRADE", str(payload.get("grade") or "—")),
        ("ABILITY ESTIMATE", f"{payload.get('ability_score', 0)}%"),
        ("SKILL INDEX", f"{payload.get('overall_skill_index', 0)}/100"),
    ]
    cx = 54
    for lbl, val in cards:
        c.setFillColor(colors.white)
        c.setStrokeColor(sage)
        c.setLineWidth(1)
        c.roundRect(cx, H - 275, 132, 54, 6, fill=1, stroke=1)
        c.setFillColor(muted)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(cx + 10, H - 236, lbl)
        c.setFillColor(pine)
        c.setFont("Helvetica-Bold", 19)
        c.drawString(cx + 10, H - 263, val)
        cx += 144

    # Archetype & top role
    arch = payload.get("archetype") or {}
    top_role = payload.get("top_role") or {}
    c.setFillColor(colors.white)
    c.setStrokeColor(honey)
    c.roundRect(54, H - 332, 564, 44, 6, fill=1, stroke=1)
    c.setFillColor(terra)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(66, H - 305, f"AI Developer Archetype: {arch.get('name', 'Assessed Engineer')}")
    c.setFillColor(slate)
    c.setFont("Helvetica", 9.5)
    role_txt = f"Top Role Readiness: {top_role.get('role', 'Software Engineer')} ({top_role.get('readiness_pct', 0)}% — {top_role.get('level', '')})" if top_role else ""
    c.drawString(66, H - 321, role_txt[:105])

    # 6-Dimension Competencies Bars (Left column)
    c.setFillColor(pine)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(54, H - 360, "Verified Engineering Competencies (ML Skillset Analyzer)")
    y = H - 382
    for comp in (payload.get("competencies") or [])[:6]:
        sc = float(comp.get("score") or 0)
        c.setFillColor(slate)
        c.setFont("Helvetica", 9.5)
        c.drawString(54, y, str(comp.get("label", ""))[:32])
        c.setFont("Helvetica-Bold", 9.5)
        c.drawRightString(290, y, f"{sc:.0f}/100")
        c.setFillColor(colors.HexColor("#DCE5E6"))
        c.roundRect(302, y - 1, 250, 9, 4, fill=1, stroke=0)
        c.setFillColor(pine if sc >= 70 else honey if sc >= 48 else terra)
        c.roundRect(302, y - 1, max(4, 250 * min(100.0, sc) / 100.0), 9, 4, fill=1, stroke=0)
        y -= 20

    # QR Code & Cryptographic Seal (Right column)
    qr_box_x = W - 210
    qr_box_y = H - 345
    c.setFillColor(colors.white)
    c.setStrokeColor(pine)
    c.setLineWidth(1.2)
    c.roundRect(qr_box_x, qr_box_y, 156, 198, 8, fill=1, stroke=1)
    try:
        qrw = qr.QrCodeWidget(verify_url)
        b = qrw.getBounds()
        size = 118
        d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
        d.add(qrw)
        renderPDF.draw(d, c, qr_box_x + 19, qr_box_y + 62)
    except Exception:
        pass
    c.setFillColor(pine)
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(qr_box_x + 78, qr_box_y + 42, "SCAN TO VERIFY")
    c.setFillColor(muted)
    c.setFont("Helvetica", 7.5)
    c.drawCentredString(qr_box_x + 78, qr_box_y + 28, "Tamper-evident Ed25519")
    c.drawCentredString(qr_box_x + 78, qr_box_y + 17, "cryptographic audit ledger")

    # Footer cryptographic hashes
    c.setStrokeColor(sage)
    c.setLineWidth(0.8)
    c.line(54, 78, W - 54, 78)
    c.setFillColor(muted)
    c.setFont("Courier", 7.5)
    c.drawString(54, 62, f"Ledger Head SHA-256 : {payload.get('head_hash', '')}")
    c.drawString(54, 50, f"Ed25519 Signature   : {str(payload.get('signature', ''))[:78]}...")
    c.drawString(54, 38, f"Public Verify URL   : {verify_url}")

    c.showPage()
    c.save()
    return buf.getvalue()
