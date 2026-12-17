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
from app.i18n import Translator, infer_params, normalize
from app.models import Property, Report, RiskAssessment
from app.services import analysis
from app.services import records as rs
from app.services.pdf_text import base_fonts, fonts_ready, fx

BRAND = colors.HexColor("#0F766E")
GRADE_COLORS = {"LOW": "#15803D", "MEDIUM": "#CA8A04", "HIGH": "#EA580C", "CRITICAL": "#B91C1C"}
VERDICT_LABEL = {"CLEAR": "Go", "CONDITIONAL": "Go with conditions", "NOT_RECOMMENDED": "No-go"}


class Markup(str):
    """A table cell that is already Paragraph markup (not escaped again)."""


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


def _summary(a: dict, t: Translator) -> str:
    """The rules-based summary in `t`'s language from the assessment's facts (the web app does the same).
    English, and languages without the templates, keep the server's text, which may be Gemini-written."""
    if t.lang == "en" or not t.has("summary.score"):
        return a.get("summary") or ""
    chain = a.get("title_chain") or {}
    parts = [t(f"summary.{a['verdict']}", None, ""), t("summary.score", {"score": a["score"], "grade": t(f"grade.{a['grade']}", None, a["grade"])})]
    if any(f["code"] == "EC_NOT_CHECKED" for f in a["factors"]):
        parts.append(t("summary.chain_not_checked"))
    elif chain.get("breaks"):
        parts.append(t("summary.chain_breaks", {"n": chain.get("total_transfers"), "from": chain.get("covered_from"), "breaks": len(chain["breaks"])}))
    else:
        parts.append(t("summary.chain_ok", {"n": chain.get("total_transfers"), "from": chain.get("covered_from")}))
    issues = "; ".join(list(dict.fromkeys(t(f"factor.{f['code']}", None, f["title"]) for f in a["factors"]))[:4])
    if issues:
        parts.append(t("summary.issues", {"issues": issues}))
    if a.get("based_on_mock_data"):
        parts.append(t("summary.mock"))
    return " ".join(x for x in parts if x)


def pdf_path_for(r: Report, lang: str) -> Path:
    """English is the report's own file; other languages are rendered on first download next to it."""
    base = Path(r.pdf_path)
    return base if lang == "en" else base.with_name(f"{base.stem}.{lang}.pdf")


def ensure_pdf(r: Report, lang: str | None) -> Path:
    lang = normalize(lang) if fonts_ready() else "en"
    path = pdf_path_for(r, lang)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        render_pdf(r.snapshot, path, lang)
    return path


def render_pdf(snap: dict, path: Path, lang: str = "en") -> None:
    regular, bold = base_fonts()
    t = Translator(lang if fonts_ready() else "en")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName=bold, textColor=BRAND, fontSize=18, leading=24, shaping=1)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName=bold, textColor=BRAND, fontSize=13, leading=17, spaceBefore=10, shaping=1)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName=regular, fontSize=9, leading=13, shaping=1)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=10.5, textColor=colors.HexColor("#475569"))
    warn = ParagraphStyle("w", parent=body, textColor=colors.HexColor("#9A3412"), backColor=colors.HexColor("#FFEDD5"), borderPadding=6, fontSize=9)
    foot = ParagraphStyle("f", parent=body, fontSize=7, leading=9, textColor=colors.HexColor("#64748B"))
    mark = ParagraphStyle("m", parent=body, fontName=bold, fontSize=48, leading=56, alignment=1, textColor=colors.Color(0.9, 0.3, 0.1, alpha=0.08))
    p, a = snap["property"], snap["assessment"]
    is_mock = p["is_mock"]

    def P(markup: str, style=body):
        return Paragraph(markup, style)

    def table(head: list[str], rows: list[list], widths, header=True):
        """Header labels are translated keys; cells are record data (escaped, with script runs)."""
        data = [[P(fx(t(h, None, h)), body) for h in head]] + [[P(c if isinstance(c, Markup) else fx(c), small) for c in r] for r in rows]
        tb = Table(data, colWidths=widths, repeatRows=1 if header else 0)
        tb.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F0FDFA") if header else colors.white),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return tb

    def status(v: str | None) -> str:
        return t(v, None, (v or "").upper()) if v else "-"

    n = t.loc

    def detail(code: str, params: dict | None, fallback: str) -> str:
        if params is None:
            params = infer_params(f"detail.{code}", fallback)
            if params is None:
                return fallback
        params = {k: n(v) if isinstance(v, str) and k != "kind" else v for k, v in params.items()}
        q = {**params, "kind": t(f"kind.{params['kind']}", None, params["kind"])} if params.get("kind") else params
        return t.own(f"detail.{code}", q, fallback)

    story = [P(fx(t("pdf.title")), h1),
             P(fx(t("pdf.generated", {"date": snap["generated_at"][:19].replace("T", " "), "id": p["id"]})), small)]
    if t.lang != "en":
        story.append(P(fx(t("pdf.machine_note")), small))
    story.append(Spacer(1, 6))
    if is_mock:
        story += [P(f"<b>{fx(t('pdf.sample_label'))}</b> {fx(t('pdf.sample_body'))}", warn), Spacer(1, 8)]
    area = t("pdf.area_value", {"sqm": f"{p['area_sqm']:,.1f}", "sqft": f"{p['area_sqm'] * 10.7639:,.0f}"}) if p["area_sqm"] else "-"
    story += [P(f"1. {fx(t('pdf.section.property'))}", h2), table(["pdf.field", "pdf.value"], [
        [t("pdf.address"), n(p["address"])], [t("pdf.state_district"), f"{n(p['state'])} / {n(p['district'])}"], [t("pdf.taluk_village"), f"{n(p['taluk'])} / {n(p['village'])}"],
        [t("pdf.survey_no"), p["survey_no"]], [t("pdf.khata_no"), p["khata_no"]], ["ULPIN", p["ulpin"]], [t("pdf.land_use"), n(p["land_use"])],
        [t("pdf.area"), area], [t("pdf.owner"), n(p["current_owner"])],
        [t("pdf.source"), t("pdf.source_sample") if is_mock else n(p["data_source"])]], [45 * mm, 125 * mm])]

    gc = GRADE_COLORS.get(a["grade"], "#334155")
    verdict = t(VERDICT_LABEL.get(a["verdict"], ""), None, a["verdict"].replace("_", " "))
    line = t("pdf.verdict_line", {"score": a["score"], "grade": t(f"grade.{a['grade']}", None, a["grade"]),
                                  "pct": round((a["confidence"] or 0) * 100), "method": t(f"pdf.method.{a['method']}", None, a["method"])})
    story += [P(f"2. {fx(t('pdf.section.verdict'))}", h2),
              P(f"<font color='{gc}'><b>{fx(verdict)}</b></font> &nbsp; {fx(line)}"), Spacer(1, 4), P(fx(_summary(a, t)))]

    story += [P(f"3. {fx(t('pdf.section.factors'))}", h2)]
    if a["factors"]:
        story.append(table(["pdf.col.severity", "pdf.col.factor", "pdf.col.detail", "pdf.col.source"], [
            [t(f"severity.{f['severity']}", None, f["severity"].upper()), t(f"factor.{f['code']}", None, f["title"]), detail(f["code"], f.get("params"), f["detail"]),
             "; ".join(f"{n(e.get('local_name') or e.get('record_type', ''))} {e.get('reference') or ''}" for e in f["evidence"] if e)] for f in a["factors"]],
            [18 * mm, 38 * mm, 80 * mm, 34 * mm]))
    else:
        story.append(P(fx(t("pdf.no_factors"))))

    tc = a["title_chain"]
    chain_status = t("pdf.breaks", {"n": len(tc["breaks"])}) if tc.get("breaks") else t("pdf.continuous")
    story += [P(f"4. {fx(t('pdf.section.chain', {'years': tc.get('years_requested', 30)}))}", h2),
              P(fx(t("pdf.chain_line", {"from": tc.get("covered_from"), "n": tc.get("total_transfers"), "status": chain_status, "score": tc.get("completeness_score")}))),
              Spacer(1, 4),
              table(["#", "pdf.col.date", "pdf.col.type", "pdf.col.from", "pdf.col.to", "pdf.col.deed_office", "pdf.col.consideration"], [
                  [tr["seq"], tr["transfer_date"], n(tr["transfer_type"]), n(tr["from_party"]), n(tr["to_party"]),
                   Markup(f"{fx(tr['deed_no'])}<br/>{fx(n(tr['registration_office']))}"), _inr(tr["consideration_inr"])]
                  for tr in snap["transfers"]], [8 * mm, 20 * mm, 26 * mm, 28 * mm, 28 * mm, 38 * mm, 22 * mm])]

    story += [P(f"5. {fx(t('pdf.section.encumbrances'))}", h2)]
    story.append(table(["pdf.col.type", "pdf.col.holder", "pdf.col.amount", "pdf.col.created", "pdf.col.released", "pdf.col.status"], [
        [t(f"kind.{e['kind']}", None, e["kind"]), n(e["holder"]), _inr(e["amount_inr"]), e["created_on"], e["released_on"] or "-", status(e["status"])] for e in snap["encumbrances"]],
        [22 * mm, 45 * mm, 28 * mm, 25 * mm, 25 * mm, 25 * mm]) if snap["encumbrances"] else P(fx(t("pdf.no_encumbrances"))))

    story += [P(f"6. {fx(t('pdf.section.litigation'))}", h2)]
    story.append(table(["pdf.col.case", "pdf.col.court", "pdf.col.type", "pdf.col.parties", "pdf.col.status"], [
        [c["case_no"], n(c["court"]), n(c["case_type"]), n(c["parties"]), status(c["status"])] for c in snap["litigation"]],
        [25 * mm, 45 * mm, 35 * mm, 45 * mm, 20 * mm]) if snap["litigation"] else P(fx(t("pdf.no_cases"))))

    if a["fraud_signals"]:
        story += [P(f"7. {fx(t('pdf.section.fraud'))}", h2), table(["pdf.col.signal", "pdf.col.severity", "pdf.col.detail"], [
            [t(f"factor.FRAUD_{f['code']}", None, f["code"]), t(f"severity.{f['severity']}", None, f["severity"].upper()), detail(f"FRAUD_{f['code']}", f.get("params"), f["detail"])]
            for f in a["fraud_signals"]], [35 * mm, 20 * mm, 115 * mm])]

    story += [PageBreak(), P(fx(t("pdf.section.annexure")), h2),
              table(["pdf.col.record", "pdf.col.reference", "pdf.col.office", "pdf.col.period", "pdf.col.retrieved"], [
                  [n(r["local_name"]), r["source_reference"], n(r["source_office"]),
                   t("pdf.period", {"from": r["period_from"], "to": r["period_to"]}) if r["period_to"] else (r["period_from"] or ""), r["retrieved_at"][:10]]
                  for r in snap["records"]], [35 * mm, 35 * mm, 50 * mm, 30 * mm, 20 * mm]),
              Spacer(1, 10), P(fx(t("pdf.disclaimer")), small)]

    def on_page(canvas, doc):
        canvas.saveState()
        f = P(fx(t("pdf.footer", {"id": p["id"], "page": doc.page})), foot)
        f.wrapOn(canvas, 175 * mm, 10 * mm)
        f.drawOn(canvas, 15 * mm, 8 * mm)
        if is_mock:
            canvas.translate(105 * mm, 150 * mm)
            canvas.rotate(35)
            w = P(fx(t("pdf.watermark")), mark)
            _, h = w.wrapOn(canvas, 200 * mm, 30 * mm)
            w.drawOn(canvas, -100 * mm, -h / 2)
        canvas.restoreState()

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=18 * mm,
                      title=t("pdf.title"), lang=t.lang).build(story, onFirstPage=on_page, onLaterPages=on_page)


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
