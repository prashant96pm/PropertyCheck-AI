"""Downloadable property verification report (PDF via ReportLab)."""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Property, Report, RiskAssessment
from app.services import analysis
from app.services import records as rs

BRAND = colors.HexColor("#0F766E")
GRADE_COLORS = {"LOW": "#15803D", "MEDIUM": "#CA8A04", "HIGH": "#EA580C", "CRITICAL": "#B91C1C"}


def _inr(v):
    return f"INR {v:,}" if v else "-"


def build_snapshot(db: Session, prop: Property, ra: RiskAssessment) -> dict:
    return {
        "property": rs.serialize_property(prop),
        "records": [rs.serialize_record(r) for r in rs.get_records(db, prop)],
        "transfers": [rs.serialize_transfer(t) for t in rs.get_transfers(db, prop)],
        "encumbrances": [rs.serialize_encumbrance(e) for e in rs.get_encumbrances(db, prop)],
        "litigation": [rs.serialize_litigation(c) for c in rs.get_litigation(db, prop)],
        "assessment": analysis.serialize_assessment(ra),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def render_pdf(snap: dict, path: Path) -> None:
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=BRAND, fontSize=18)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=BRAND, fontSize=13, spaceBefore=10)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#475569"))
    warn = ParagraphStyle("w", parent=body, textColor=colors.HexColor("#9A3412"), backColor=colors.HexColor("#FFEDD5"), borderPadding=6, fontSize=9)
    p, a = snap["property"], snap["assessment"]
    is_mock = p["is_mock"]

    def table(rows, widths, header=True):
        t = Table([[Paragraph(str(c), small if i else body) for c in r] for i, r in enumerate(rows)], colWidths=widths, repeatRows=1 if header else 0)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F0FDFA") if header else colors.white),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    story = [Paragraph("PropertyCheck AI: Property Verification Report", h1),
             Paragraph(f"Generated {snap['generated_at'][:19].replace('T', ' ')} UTC &nbsp; | &nbsp; Property ID {p['id']}", small), Spacer(1, 6)]
    if is_mock:
        story += [Paragraph("<b>SAMPLE DATA.</b> This report was produced from synthetic mock records because no authorised live source is configured "
                            "for this state. It is not a government record and must not be relied on for any transaction.", warn), Spacer(1, 8)]
    story += [Paragraph("1. Property", h2), table([
        ["Field", "Value"], ["Address", p["address"]], ["State / District", f"{p['state']} / {p['district']}"], ["Taluk / Village", f"{p['taluk']} / {p['village']}"],
        ["Survey No.", p["survey_no"]], ["Khata No.", p["khata_no"]], ["ULPIN", p["ulpin"]], ["Land use", p["land_use"]],
        ["Area", f"{p['area_sqm']:,.1f} sq.m ({p['area_sqm'] * 10.7639:,.0f} sq.ft)" if p["area_sqm"] else "-"], ["Owner of record", p["current_owner"]],
        ["Data source", f"{p['data_source']}{' (MOCK)' if is_mock else ''}"]], [45 * mm, 125 * mm])]

    gc = GRADE_COLORS.get(a["grade"], "#334155")
    story += [Paragraph("2. Verdict", h2),
              Paragraph(f"<font color='{gc}'><b>{a['verdict'].replace('_', ' ')}</b></font> &nbsp; Risk score <b>{a['score']}/100</b> ({a['grade']}) &nbsp; "
                        f"Data completeness {a['confidence']:.0%} &nbsp; Method: {a['method']}", body), Spacer(1, 4), Paragraph(a["summary"] or "", body)]

    story += [Paragraph("3. Risk factors", h2)]
    if a["factors"]:
        story.append(table([["Severity", "Factor", "Detail", "Source"]] + [[f["severity"].upper(), f["title"], f["detail"],
                     "; ".join(f"{e.get('local_name') or e.get('record_type', '')} {e.get('reference') or ''}" for e in f["evidence"] if e)] for f in a["factors"]],
                     [18 * mm, 38 * mm, 80 * mm, 34 * mm]))
    else:
        story.append(Paragraph("No risk factors identified in the available records.", body))

    tc = a["title_chain"]
    story += [Paragraph(f"4. Title chain ({tc.get('years_requested', 30)}-year search)", h2),
              Paragraph(f"Traced from {tc.get('covered_from')}; {tc.get('total_transfers')} transfers; "
                        f"{'continuous' if not tc.get('breaks') else str(len(tc['breaks'])) + ' break(s)'}; completeness {tc.get('completeness_score')}/100.", body), Spacer(1, 4),
              table([["#", "Date", "Type", "From", "To", "Deed / Office", "Consideration"]] + [
                  [t["seq"], t["transfer_date"], t["transfer_type"], t["from_party"], t["to_party"], f"{t['deed_no']}<br/>{t['registration_office']}", _inr(t["consideration_inr"])]
                  for t in snap["transfers"]], [8 * mm, 20 * mm, 26 * mm, 28 * mm, 28 * mm, 38 * mm, 22 * mm])]

    story += [Paragraph("5. Encumbrances", h2)]
    story.append(table([["Type", "Holder", "Amount", "Created", "Released", "Status"]] + [
        [e["kind"], e["holder"], _inr(e["amount_inr"]), e["created_on"], e["released_on"] or "-", e["status"].upper()] for e in snap["encumbrances"]],
        [22 * mm, 45 * mm, 28 * mm, 25 * mm, 25 * mm, 25 * mm]) if snap["encumbrances"] else Paragraph("No encumbrances recorded in the EC period.", body))

    story += [Paragraph("6. Litigation", h2)]
    story.append(table([["Case", "Court", "Type", "Parties", "Status"]] + [
        [c["case_no"], c["court"], c["case_type"], c["parties"], c["status"].upper()] for c in snap["litigation"]],
        [25 * mm, 45 * mm, 35 * mm, 45 * mm, 20 * mm]) if snap["litigation"] else Paragraph("No cases found in the courts checked.", body))

    if a["fraud_signals"]:
        story += [Paragraph("7. Fraud signals", h2), table([["Signal", "Severity", "Detail"]] + [[f["code"], f["severity"].upper(), f["detail"]] for f in a["fraud_signals"]],
                                                         [35 * mm, 20 * mm, 115 * mm])]

    story += [PageBreak(), Paragraph("Annexure: records relied on", h2),
              table([["Record", "Reference", "Issuing office", "Period", "Retrieved"]] + [
                  [r["local_name"], r["source_reference"], r["source_office"], f"{r['period_from'] or ''} {('to ' + r['period_to']) if r['period_to'] else ''}", r["retrieved_at"][:10]]
                  for r in snap["records"]], [35 * mm, 35 * mm, 50 * mm, 30 * mm, 20 * mm]),
              Spacer(1, 10),
              Paragraph("Disclaimer: This report summarises records available to PropertyCheck AI at the time of generation. It is not a legal opinion or a certified copy. "
                        "Obtain certified copies from the issuing office and an advocate's title opinion before any transaction.", small)]

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(15 * mm, 10 * mm, f"PropertyCheck AI report | {p['id']} | page {doc.page}")
        if is_mock:
            canvas.setFont("Helvetica-Bold", 48)
            canvas.setFillColor(colors.Color(0.9, 0.3, 0.1, alpha=0.08))
            canvas.translate(105 * mm, 150 * mm)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "SAMPLE DATA")
        canvas.restoreState()

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=18 * mm,
                      title="PropertyCheck AI Verification Report").build(story, onFirstPage=on_page, onLaterPages=on_page)


def generate_report(db: Session, prop: Property, user_id: str | None) -> Report:
    ra = analysis.latest_assessment(db, prop.id) or analysis.run_assessment(db, prop, user_id)
    snap = build_snapshot(db, prop, ra)
    out_dir = get_settings().storage_dir / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    rpt = Report(property_id=prop.id, user_id=user_id, risk_assessment_id=ra.id, pdf_path="", snapshot=snap)
    db.add(rpt)
    db.flush()
    path = out_dir / f"{rpt.id}.pdf"
    render_pdf(snap, path)
    rpt.pdf_path = str(path)
    db.commit()
    db.refresh(rpt)
    return rpt


def share(db: Session, rpt: Report) -> str:
    if not rpt.share_token:
        rpt.share_token = secrets.token_urlsafe(24)
        db.commit()
    return rpt.share_token


def serialize_report(r: Report) -> dict:
    a = r.snapshot.get("assessment", {})
    p = r.snapshot.get("property", {})
    return {"id": r.id, "property_id": r.property_id, "created_at": r.created_at.isoformat(), "share_token": r.share_token,
            "score": a.get("score"), "grade": a.get("grade"), "verdict": a.get("verdict"), "address": p.get("address"), "is_mock": p.get("is_mock")}
